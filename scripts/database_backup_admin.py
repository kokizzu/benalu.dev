"""Inspect, install, and cut over the Benalu database backup timers."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
REMOTE = r'''
import os
from pathlib import Path
import signal
import subprocess
import tempfile

LABELS = ('unleash2', 'yod', 'data3luwes', 'data4luwes')
RUNNER = Path('/usr/local/sbin/benalu-daily-database-backup.py')
OLD_TIMER = 'data3-daily-backup.timer'
OLD_JOB = 'data3-daily-backup.service'

def run(*args):
    subprocess.run(args, check=True)

def active(unit):
    return subprocess.run(['systemctl', 'is-active', '--quiet', unit]).returncode == 0

def timer(label):
    return f'benalu-db-backup@{label}.timer'

def legacy():
    matches = []
    for p in Path('/proc').iterdir():
        if not p.name.isdecimal():
            continue
        try:
            argv = (p / 'cmdline').read_bytes().split(b'\0')
        except (OSError, ProcessLookupError):
            continue
        if len(argv) == 3 and argv[0].rsplit(b'/', 1)[-1] == b'bash' and argv[1] in (b'/root/db_backup.sh', b'./db_backup.sh', b'db_backup.sh'):
            if argv[1].startswith(b'/') or (p / 'cwd').resolve() == Path('/root'):
                matches.append(p)
    return matches

def inspect():
    for p in legacy():
        children = (p / 'task' / p.name / 'children').read_text().split()
        print('LEGACY_LOOP', p.name, [(pid, (Path('/proc') / pid / 'comm').read_text().strip())
                                     for pid in children if (Path('/proc') / pid / 'comm').exists()])
    run('systemctl', 'list-timers', '--all', '--no-pager', 'benalu-db-backup@*', OLD_TIMER)
    for label in LABELS:
        path = Path('/root/backup')
        files = sorted(path.glob(f'db_backup_{label}_*.sql.xz'))
        print('BACKUP_FILES', label, [(p.name, p.stat().st_size) for p in files[-5:]])
        for staged in path.glob(f'.{label}-*.part'):
            print('BACKUP_IN_PROGRESS', label, staged.stat().st_size)
        service = f'benalu-db-backup@{label}.service'
        run('systemctl', 'show', service, '-p', 'ActiveState', '-p', 'SubState', '-p', 'Result')
        records = subprocess.run(['journalctl', '-q', '-o', 'cat', '-u', service, '-n', '20'],
                                 capture_output=True, text=True, check=True).stdout
        for line in records.splitlines():
            if line.startswith(('BACKUP_VERIFIED ', 'BACKUP_RETENTION_PLAN ', label + ': ')):
                print(line)

def install_file(path, content, mode):
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as staged:
        staged.write(content)
    os.chmod(staged.name, mode)
    os.replace(staged.name, path)

if MODE in ('inspect', 'install'):
    with tempfile.NamedTemporaryFile('w', suffix='.py') as staged:
        staged.write(WORKER)
        staged.flush()
        run('/usr/bin/python3', staged.name, 'check-config')

if MODE == 'install':
    install_file(RUNNER, WORKER, 0o700)
    directory = Path('/etc/systemd/system')
    service = directory / 'benalu-db-backup@.service'
    unit = directory / 'benalu-db-backup@.timer'
    install_file(service, SERVICE, 0o644)
    install_file(unit, TIMER, 0o644)
    run('systemd-analyze', 'verify', str(service), str(unit))
    run('systemctl', 'daemon-reload')
    run('systemctl', 'enable', '--now', *(timer(label) for label in LABELS))
    for label in LABELS:
        run('systemctl', 'is-active', timer(label))
    if active(OLD_TIMER):
        run('systemctl', 'disable', '--now', OLD_TIMER)
    if not active(OLD_JOB) and not active('data3-verified-backup.service'):
        print('DATA3_REPLACEMENT_TIMER_ACTIVE')
elif MODE == 'retire':
    for label in LABELS:
        run('systemctl', 'is-enabled', timer(label))
        run('systemctl', 'is-active', timer(label))
    matches = legacy()
    if len(matches) != 1:
        raise SystemExit(f'Expected exactly one legacy loop, found {len(matches)}')
    p = matches[0]
    children = (p / 'task' / p.name / 'children').read_text().split()
    if any((Path('/proc') / pid / 'comm').read_text().strip() != 'sleep' for pid in children):
        raise SystemExit('Legacy loop has an active child; wait before retiring it')
    print('RETIRE_LEGACY_LOOP', p.name, flush=True)
    os.kill(int(p.name), signal.SIGTERM)
elif MODE == 'smoke':
    run('systemctl', 'start', '--no-block', 'benalu-db-backup@unleash2.service',
        'benalu-db-backup@yod.service')

inspect()
'''

SERVICE = """[Unit]
Description=Verified PostgreSQL backup for %i
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
Nice=10
TimeoutStartSec=infinity
UMask=0077
ExecStart=/usr/bin/python3 /usr/local/sbin/benalu-daily-database-backup.py %i
"""

TIMER = """[Unit]
Description=Daily PostgreSQL backup for %i

[Timer]
OnCalendar=*-*-* 03:00:00 Asia/Singapore
RandomizedDelaySec=15min
Persistent=true

[Install]
WantedBy=timers.target
"""


def publish():
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()
    branch = git('branch', '--show-current')
    remote = git('config', f'branch.{branch}.remote')
    assert git('remote', 'get-url', remote) in (
        'git@github.com:kokizzu/benalu.dev.git', 'https://github.com/kokizzu/benalu.dev.git')
    ref = f'refs/heads/{branch}'
    assert branch in ('main', 'master')
    assert git('ls-remote', '--symref', remote, 'HEAD').startswith(f'ref: {ref}\tHEAD')
    assert git('config', f'branch.{branch}.merge') == ref
    assert git('rev-parse', 'HEAD') == git('ls-remote', remote, ref).split()[0]
    assert not git('diff', '--cached', '--name-only')
    for private in ('serverBackup/etc/example', 'server-config-private/example.tar.gz'):
        git('check-ignore', '--', private)
    paths = ('.gitignore', 'Makefile', 'SERVER-CONFIG-RESTORE.md', 'scripts/database_backup_admin.py',
             'scripts/daily_database_backup.py')
    subprocess.run(['git', 'add', '--', *paths], cwd=ROOT, check=True)
    assert set(git('diff', '--cached', '--name-only').splitlines()) == set(paths)
    git('diff', '--cached', '--check')
    subprocess.run(['git', 'diff', '--cached', '--stat'], cwd=ROOT, check=True)
    subprocess.run(['git', 'commit', '-m', 'Schedule verified daily database backups'], cwd=ROOT, check=True)
    subprocess.run(['git', 'push', remote, f'HEAD:{ref}'], cwd=ROOT, check=True)


mode = sys.argv[1]
if mode == 'publish':
    publish()
elif mode == 'test':
    import lzma
    import tempfile
    import daily_database_backup as worker

    with tempfile.TemporaryDirectory() as directory:
        worker.DIRECTORY = Path(directory)
        archives = [worker.DIRECTORY / f'db_backup_yod_2026-12-0{i}_030000.sql.xz'
                    for i in range(1, 6)]
        for index, path in enumerate(archives):
            path.write_bytes(b'invalid' if index == 2 else lzma.compress(b'PGDMP'))
        unrelated = worker.DIRECTORY / 'db_backup_unleash2_2026-12-01_030000.sql.xz'
        unrelated.touch()
        worker.prune('yod', archives[4])
        assert not archives[0].exists()
        assert all(path.exists() for path in (*archives[1:], unrelated))
        print('Retention check passed')
elif mode in ('inspect', 'install', 'retire', 'smoke'):
    worker = (ROOT / 'scripts/daily_database_backup.py').read_text()
    compile(worker, 'daily_database_backup.py', 'exec')
    compile(REMOTE, '<remote admin>', 'exec')
    payload = ''.join(f'{key} = {value!r}\n' for key, value in (
        ('MODE', mode), ('WORKER', worker), ('SERVICE', SERVICE), ('TIMER', TIMER)))
    subprocess.run(['ssh', '-x', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=15',
                    'root@benalu.dev', 'python3', '-'],
                   input=payload + REMOTE, text=True, check=True)
else:
    raise SystemExit('Unknown maintenance command')
