"""Run one PostgreSQL export from the root-only legacy connection settings."""
import datetime
import fcntl
import lzma
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

LABELS = ('unleash2', 'yod', 'data3luwes', 'data4luwes')
CONFIG = Path('/root/db_backup.sh')
DIRECTORY = Path('/root/backup')


def export_command(label):
    lines = CONFIG.read_text().splitlines()
    matches = [
        lines[index - 1].strip().rstrip('\\').strip()
        for index, line in enumerate(lines) if index and not line.lstrip().startswith('#')
        and 'db_backup_' + label in line and 'pg_dump' in lines[index - 1]
    ]
    if len(matches) != 1:
        raise ValueError(f'Expected one export command for {label}')
    command = matches[0]
    if not command.startswith(('ssh ', 'sshpass ')) or 'xz' not in command:
        raise ValueError(f'Unexpected export command for {label}')
    command = command.replace(' | xz - -c"', ' | xz -0 -c"')
    if subprocess.run(['bash', '-n', '-c', command], capture_output=True).returncode:
        raise ValueError(f'Invalid export command for {label}')
    return command


def valid(path):
    if subprocess.run(['xz', '-t', '--', path], capture_output=True).returncode:
        return False
    try:
        with lzma.open(path, 'rb') as dump:
            return dump.read(5) == b'PGDMP'
    except (EOFError, OSError, lzma.LZMAError):
        return False


def prune(label, newest):
    pattern = re.compile(rf'db_backup_{label}_\d{{4}}-\d{{2}}-\d{{2}}_\d{{6}}\.sql\.xz')
    candidates = sorted(
        (path for path in DIRECTORY.iterdir()
         if pattern.fullmatch(path.name) and path.is_file() and not path.is_symlink()),
        reverse=True,
    )
    retained = []
    obsolete = []
    for path in candidates:
        if len(retained) == 3:
            obsolete.append(path)
        elif path == newest or valid(path):
            retained.append(path)
    if len(retained) == 3:
        print('BACKUP_RETENTION_PLAN', label, [p.name for p in retained],
              [p.name for p in obsolete], flush=True)
        for path in obsolete:
            path.unlink()
            print('BACKUP_PRUNED', path.name, flush=True)


def capture(label):
    command = export_command(label)
    with tempfile.NamedTemporaryFile(dir=DIRECTORY, prefix=f'.{label}-', suffix='.part') as staged:
        result = subprocess.run(['bash', '-o', 'pipefail', '-c', command],
                                stdout=staged, stderr=subprocess.PIPE)
        if result.returncode:
            message = result.stderr.lower()
            reason = next((name for needle, name in (
                (b'could not resolve', 'DNS resolution failed'),
                (b'permission denied', 'authentication rejected'),
                (b'pg_dump: error', 'pg_dump failed'),
            ) if needle in message), 'export failed')
            raise SystemExit(f'{label}: {reason} (exit {result.returncode})')
        source = Path(staged.name)
        if not valid(source):
            raise SystemExit(f'{label}: archive integrity or format check failed')
        if shutil.which('pg_restore'):
            with subprocess.Popen(['xz', '-dc', '--', source], stdout=subprocess.PIPE) as decoded:
                restored = subprocess.run(['pg_restore', '-f', '/dev/null'],
                                          stdin=decoded.stdout, capture_output=True)
                decoded.stdout.close()
                if decoded.wait() or restored.returncode:
                    raise SystemExit(f'{label}: PostgreSQL archive read failed')
        stamp = datetime.datetime.now().strftime('%Y-%m-%d_%H%M%S')
        output = DIRECTORY / f'db_backup_{label}_{stamp}.sql.xz'
        os.fsync(staged.fileno())
        os.link(source, output)
        print('BACKUP_VERIFIED', label, output, output.stat().st_size, flush=True)
        prune(label, output)


if __name__ == '__main__':
    label = sys.argv[1]
    if label == 'check-config':
        for label in LABELS:
            export_command(label)
            print('BACKUP_CONFIG_OK', label)
    elif label in LABELS:
        with open(f'/run/lock/benalu-db-backup-{label}.lock', 'a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            capture(label)
    else:
        raise SystemExit('Unknown backup label')
