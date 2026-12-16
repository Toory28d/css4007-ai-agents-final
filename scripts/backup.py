"""Consistent online SQLite snapshot. Never overwrite an existing backup."""
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def backup(source, folder):
    source = Path(source).resolve(strict=True)
    folder = Path(folder)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = folder / datetime.now(timezone.utc).strftime('supportflow-%Y%m%dT%H%M%S%fZ.sqlite3')
    target.touch(mode=0o600, exist_ok=False)
    from contextlib import closing
    with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(target)) as dest:
        src.backup(dest)
        if dest.execute('PRAGMA integrity_check').fetchone() != ('ok',):
            raise RuntimeError('Backup integrity check failed')
    return target


if __name__ == '__main__':
    print(backup(os.environ['DB_PATH'], os.getenv('BACKUP_DIR','backups')))
