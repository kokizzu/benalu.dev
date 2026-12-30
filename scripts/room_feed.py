"""Publish only the four public fields used by the boarding-house listing."""
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

SQL = '''SELECT r."roomName", r."basePriceIDR", r."roomSize",
 COALESCE(MAX(CASE WHEN b."deletedAt"=0 THEN b."dateEnd" END),'')
 FROM "rooms" r LEFT JOIN "bookings" b ON b."roomId"=r."id"
 WHERE r."deletedAt"=0 GROUP BY r."id" ORDER BY r."roomName"'''
LUA = """
local c=require('net.box').connect('127.0.0.1:3301',{
    user=os.getenv('TARANTOOL_USER_NAME'), password=os.getenv('TARANTOOL_USER_PASSWORD'),
    wait_connected=10})
assert(c:wait_connected(10))
local rows=c:eval([==[
local result,err=box.execute([=[%s]=])
assert(result,tostring(err))
return result.rows
]==])
print(require('json').encode(rows))
c:close()
os.exit(0)
""" % SQL


def public_feed(rows):
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date().isoformat()
    rooms = {}
    for name, price, size, date in rows:
        name = name.strip().upper()
        if not re.fullmatch('[A-J][0-9][A-Z0-9]*', name) or name in rooms:
            raise ValueError('Invalid room identity')
        if type(price) is not int or price < 0:
            raise ValueError('Invalid price')
        if not price:
            continue
        # Match the legacy thousands conversion in room_state.public_rows.
        size = (size or '').strip() or '3x4'
        if not re.fullmatch(r'\d+(?:\.\d+)?\s*x\s*\d+(?:\.\d+)?', size):
            raise ValueError('Invalid room size')
        rooms[name] = dict(name=name, normalPrice=price*1000 if price < 10000 else price,
                           size=size, availableAt=dt.date.fromisoformat(date or today).isoformat())
    if not rooms:
        raise ValueError('Refusing an empty listing')
    return list(rooms.values())


def query():
    result = subprocess.run(['docker', 'exec', '-i', 'kostjc-tarantool', 'tarantool', '-'],
                            input=LUA, text=True, capture_output=True, check=True, timeout=30)
    return public_feed(json.loads(result.stdout))


def publish(path, rooms):
    if path.is_symlink() or path.parent.resolve() != path.parent:
        raise ValueError('Unsafe feed path')
    payload = json.dumps(rooms, separators=(',', ':')) + '\n'
    if path.exists() and path.read_text() == payload:
        return 'unchanged'
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
        os.fchmod(f.fileno(), 0o644)
    os.replace(f.name, path)
    return 'updated'


if __name__ == '__main__':
    rooms = query()
    target = Path('/var/www/html/rooms.json')
    owner = target.parent.stat()
    os.setgroups([])
    os.setgid(owner.st_gid)
    os.setuid(owner.st_uid)
    print('Public rooms', len(rooms), publish(target, rooms))
