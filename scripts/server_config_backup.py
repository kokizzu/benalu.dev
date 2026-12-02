"""Capture host configuration with ownership, modes, ACLs and symlinks."""
import datetime
import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SSH = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=15', 'root@benalu.dev', 'python3', '-']
REMOTE = r'''
import json, os, pathlib, re, subprocess, sys

roots = ['/etc', '/usr/local/bin', '/usr/local/sbin', '/var/spool/cron', '/var/lib/letsencrypt', '/var/lib/systemd/timers']
skip = {'.cache','.git','node_modules','backup','backups','data','_tmpdb','logs','log','tmp','dist','vendor','__pycache__','.local','.npm','.cargo','mail','Maildir'}
extensions = {'.sh','.bash','.zsh','.py','.pl','.rb','.lua','.conf','.ini','.toml','.yaml','.yml','.service','.timer','.socket','.pem','.crt','.key','.cnf','.env','.cfg','.properties','.caddyfile'}
for base in ['/root','/home','/opt','/srv','/var/www']:
    for directory, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in skip]
        for name in files:
            file = pathlib.Path(directory,name)
            try:
                info = file.lstat()
            except FileNotFoundError:
                continue
            if info.st_size > 16*1024*1024:
                continue
            if file.suffix.lower() in extensions or name.startswith(('.env','.bash','.zsh')) or name in ('Dockerfile','Makefile','Caddyfile','authorized_keys') or (info.st_mode & 0o111 and file.is_file() and file.open('rb').read(2)==b'#!'):
                roots.append(str(file))
        for d in dirs:
            file = pathlib.Path(directory,d)
            if file.is_symlink() and file.name in ('config','conf','certs','.ssh'):
                roots.append(str(file))
paths=sorted(set(p.lstrip('/') for p in roots if os.path.lexists(p)))
if MODE=='inventory':
    print('PATH_COUNT',len(paths))
    for root in ['/etc','/root','/home','/opt','/srv','/var/www','/usr/local','/var']:
        print(root,sum(p==root[1:] or p.startswith(root[1:]+'/') for p in paths))
    for p in paths:
        if re.search(r'compose|backup|nginx|systemd|letsencrypt',p,re.I): print('SELECTED',p)
else:
    args=['tar','--acls','--xattrs','--numeric-owner','-C','/','-czf','-','--null','--verbatim-files-from','-T','-']
    subprocess.run(args,input=b''.join(os.fsencode(p)+b'\0' for p in paths),check=True)
'''

mode = sys.argv[1]
if mode in ('review', 'publish'):
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()

    branch = git('branch', '--show-current')
    remote = git('config', f'branch.{branch}.remote')
    assert git('remote', 'get-url', remote) in ('git@github.com:kokizzu/benalu.dev.git', 'https://github.com/kokizzu/benalu.dev.git')
    assert branch in ('main','master') and git('ls-remote','--symref',remote,'HEAD').startswith(f'ref: refs/heads/{branch}\tHEAD')
    assert git('config',f'branch.{branch}.merge') == f'refs/heads/{branch}'
    assert git('rev-parse','HEAD') == git('ls-remote',remote,f'refs/heads/{branch}').split()[0]
    assert not git('diff','--cached','--name-only')
    paths = ['.gitignore','Makefile','scripts/server_config_backup.py','SERVER-CONFIG-RESTORE.md']
    assert not git('ls-files','server-config-private')
    git('check-ignore','server-config-private/probe')
    print(git('status','--short'))
    git('diff','--check','--',*paths)
    diff = git('diff','--','.gitignore','Makefile')
    print(diff)
    if mode == 'publish':
        expected_prefixes = ('+++', '+/server-config-private/', '+.PHONY: inventory-server-config', '+inventory-server-config:', '+backup-server-config:', '+review-server-config-backup:', '+publish-server-config-backup:', '+\tpython3 -B scripts/server_config_backup.py', '+')
        assert all(line in ('+', '-','--- a/.gitignore','--- a/Makefile') or line.startswith('+++') or (line.startswith('+') and any(line.startswith(prefix) for prefix in expected_prefixes[:-1])) for line in diff.splitlines() if line.startswith(('+','-'))), 'Existing edits overlap backup paths'
        print(git('add','--',*paths))
        print(git('diff','--cached','--check'))
        print(git('diff','--cached','--stat'))
        assert set(git('diff','--cached','--name-only').splitlines()) == set(paths)
        assert not git('ls-files','server-config-private')
        print(git('commit','-m','Document and capture private host configuration backups'))
        subprocess.run(['git','push',remote,f'HEAD:refs/heads/{branch}'],cwd=ROOT,check=True)
    sys.exit(0)
source = f'MODE = {mode!r}\n' + REMOTE
if mode == 'inventory':
    subprocess.run(SSH, input=source, text=True, check=True)
else:
    assert mode == 'capture'
    directory = ROOT / 'server-config-private'
    subprocess.run(['git','check-ignore','-q','server-config-private/probe'],cwd=ROOT,check=True)
    directory.mkdir(mode=0o700, exist_ok=True)
    assert not directory.is_symlink()
    directory.chmod(0o700)
    timestamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    destination = directory / f'benalu-config-{timestamp}.tar.gz'
    with tempfile.NamedTemporaryFile(dir=directory) as staged:
        subprocess.run(SSH, input=source.encode(), stdout=staged, check=True)
        staged.flush()
        with tarfile.open(staged.name,'r:gz') as archive:
            members = archive.getmembers()
            for prefix in ('etc/nginx/', 'etc/letsencrypt/', 'etc/systemd/system/'):
                assert any(member.name.startswith(prefix) for member in members), prefix
        subprocess.run(['gzip','-t',staged.name],check=True)
        with open(staged.name,'rb') as stream:
            checksum = hashlib.file_digest(stream,'sha256').hexdigest()
        os.link(staged.name,destination)
    receipt = destination.with_suffix('.gz.sha256')
    with receipt.open('x') as stream:
        stream.write(f'{checksum}  {destination.name}\n')
    receipt.chmod(0o600)
    print('VERIFIED', destination, destination.stat().st_size, len(members), checksum)
