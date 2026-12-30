"""Preview and install the server-local Kostjc feed and the two built JS files."""
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import publish_rooms
import room_state

ROOT = room_state.ROOT
UNIT = 'kostjc-room-feed'
SERVICE = """[Unit]
Description=Publish public Kostjc room availability
After=docker.service

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I -B /usr/local/sbin/kostjc-room-feed.py
TimeoutStartSec=60
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ReadWritePaths=/var/www/html
ProtectHome=yes
RestrictAddressFamilies=AF_UNIX
"""
TIMER = """[Unit]
Description=Refresh public Kostjc rooms every five minutes

[Timer]
OnCalendar=*:0/5
AccuracySec=5s
Persistent=true

[Install]
WantedBy=timers.target
"""

REMOTE = """
import base64, hashlib, json, os, subprocess, tempfile
from pathlib import Path
def run(*args):
    subprocess.run(args,check=True)

def current(path):
    if path.is_symlink() or path.resolve()!=path:
        raise ValueError('Unexpected path')
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None

def write(path, body, mode):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
        os.fchmod(f.fileno(), mode)
    os.replace(f.name,path)

files={Path(k):base64.b64decode(v) for k,v in encoded.items()}
web=Path('/var/www/html')
feed=web/'rooms.json'
worker=Path('/usr/local/sbin/kostjc-room-feed.py')
state={str(p):current(p) for p in files}
if action=='preview':
    ns={'__name__':'preview'}
    exec(files[worker],ns)
    print(json.dumps([state,ns['query']()]))
elif action=='install':
    if state!=expected or (not state[str(worker)] and current(feed) is not None):
        raise ValueError('Production changed or feed already exists, inspect first')
    private=Path('/var/backups/kostjc-room-feed')
    private.mkdir(mode=0o700,exist_ok=True)
    if private.resolve()!=private or private.stat().st_uid or private.stat().st_mode & 0o077:
        raise ValueError('Unsafe rollback directory')
    for path in files:
        if state[str(path)]:
            backup=private/(path.name+'.'+state[str(path)])
            if not backup.exists():
                write(backup,path.read_bytes(),0o600)
            if current(backup)!=state[str(path)]:
                raise ValueError('Rollback mismatch')
    for path,body in files.items():
        if not path.is_relative_to(web):
            write(path,body,0o755 if path==worker else 0o644)
    run('systemd-analyze','verify','kostjc-room-feed.service','kostjc-room-feed.timer')
    run('systemctl','daemon-reload')
    run('systemctl','start','kostjc-room-feed.service')
    run('systemctl','enable','--now','kostjc-room-feed.timer')
    owner=web.stat()
    os.setgroups([])
    os.setgid(owner.st_gid)
    os.setuid(owner.st_uid)
    for path,body in files.items():
        if path.is_relative_to(web):
            if current(path)!=state[str(path)]:
                raise ValueError('Asset changed')
            write(path,body,0o644)
elif action=='verify':
    for path,body in files.items():
        if current(path)!=hashlib.sha256(body).hexdigest():
            raise ValueError('Deployment mismatch: '+str(path))
    run('systemctl','is-enabled','kostjc-room-feed.timer')
    run('systemctl','is-active','kostjc-room-feed.timer')
    run('systemctl','show','kostjc-room-feed.service','-p','Result','-p','ExecMainExitTimestamp')
    run('systemctl','list-timers','--no-pager','kostjc-room-feed.timer')
    ns={'__name__':'verify'}
    exec(files[worker],ns)
    rows=ns['query']()
    if rows!=json.loads(feed.read_text()):
        raise ValueError('Feed differs from production')
    print('Verified rooms',len(rows),'SHA256',current(feed))
"""


def main(action):
    if action == 'build':
        subprocess.run(['npm','run','build'],cwd=ROOT,check=True)
        return
    host, path = publish_rooms.target().split(':')
    if path.rstrip('/') != '/var/www/html':
        raise ValueError('Check deployment root')
    files = {
        '/usr/local/sbin/kostjc-room-feed.py': (ROOT/'scripts/room_feed.py').read_bytes(),
        '/etc/systemd/system/'+UNIT+'.service': SERVICE.encode(),
        '/etc/systemd/system/'+UNIT+'.timer': TIMER.encode(),
    }
    for name in ('bundle.js.map','bundle.js'):
        files[path+'/build/'+name] = (ROOT/'public/build'/name).read_bytes()
    if b'/rooms.json' not in files[path+'/build/bundle.js']:
        raise ValueError('Build the feed client first')
    hashes = {k:hashlib.sha256(v).hexdigest() for k,v in files.items()}
    expected = {}
    if action == 'install':
        with room_state.storage() as db:
            expected, planned = room_state.load(db,'feed-preview')
        if hashes != planned:
            raise ValueError('Preview these files before installing')
    encoded = {k:base64.b64encode(v).decode() for k,v in files.items()}
    payload = f'action={action!r}\nencoded={encoded!r}\nexpected={expected!r}\n'+REMOTE
    result = subprocess.run(['ssh','-x','-a','-oBatchMode=yes','-oStrictHostKeyChecking=yes',
                             host,'python3','-I','-'], input=payload, text=True,
                            stdout=subprocess.PIPE,check=True,timeout=120)
    if action != 'preview':
        print(result.stdout)
        return
    current, rows = json.loads(result.stdout)
    original = room_state.parse_rooms((ROOT/'src/rooms.js').read_text())
    existing = {r['name']:r for group in original.values() for r in group}
    changed = sum(any(existing.get(r['name'],{}).get(k)!=v for k,v in r.items()) for r in rows)
    print('Bundled',len(existing),'live',len(rows),'changed or new',changed)
    for key in ('normalPrice','size','availableAt'):
        print(key, sum(existing.get(r['name'],{}).get(key)!=r[key] for r in rows))
    print('removed',len(set(existing)-{r['name'] for r in rows}))
    for name in files:
        print(name,current[name],'->',hashes[name])
    print('Publish /var/www/html/rooms.json and enable',UNIT+'.timer')
    with room_state.storage() as db:
        room_state.save(db,'feed-preview',[current,hashes])


if __name__=='__main__':
    main(sys.argv[1])
