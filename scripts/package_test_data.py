"""Export a portable test snapshot without login credentials or live sessions."""
import argparse
import hashlib
import json
import secrets
import shutil
import sqlite3
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def package(data_dir, output):
    data_dir = Path(data_dir).resolve()
    output = Path(output).resolve()
    source_db = data_dir / 'platform.db'
    if not source_db.is_file():
        raise ValueError(f'Database not found: {source_db}')
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        database = root / 'platform.db'
        with sqlite3.connect(source_db.as_uri() + '?mode=ro', uri=True) as source:
            with sqlite3.connect(database) as target:
                source.backup(target)
        with sqlite3.connect(database) as target:
            target.execute('PRAGMA journal_mode=DELETE')
            target.execute('PRAGMA secure_delete=ON')
            target.execute('DELETE FROM sessions')
            for (user_id,) in target.execute('SELECT id FROM users').fetchall():
                # Preserve the expected salt:hash format for bootstrap password reset.
                target.execute('UPDATE users SET password=? WHERE id=?',
                               (secrets.token_hex(16) + ':' + secrets.token_hex(64), user_id))
            target.commit()
            target.execute('VACUUM')
            if target.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('Snapshot database integrity check failed')
            tables = [row[0] for row in target.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            counts = {table: target.execute('SELECT count(*) FROM "' +
                      table.replace('"', '""') + '"').fetchone()[0] for table in tables}
            # Every attachment referenced by the snapshot must be present and portable.
            paths = set()
            for table in ('files', 'product_files', 'company_documents'):
                paths.update(row[0] for row in target.execute(f'SELECT path FROM {table}') if row[0])
        (root / 'files').mkdir()
        for path in sorted(paths):
            relative = Path(path)
            if relative.is_absolute() or '..' in relative.parts or relative.parts[0] != 'files':
                raise ValueError(f'Non-portable attachment path: {path}')
            source_file = data_dir / relative
            if not source_file.resolve().is_relative_to(data_dir):
                raise ValueError(f'Attachment outside data directory: {path}')
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source_file, destination)
        files = {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
                 for path in sorted(root.rglob('*')) if path.is_file()}
        manifest = {
            'created_at': datetime.now(timezone.utc).isoformat(),
            'description': 'Backend test data and referenced attachments',
            'credentials': 'Sessions removed; all passwords invalidated. Configure BOOTSTRAP_USER and BOOTSTRAP_PASSWORD before starting.',
            'tables': counts,
            'sha256': files,
        }
        (root / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        output.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(output, 'w:gz') as archive:
            for name in ('platform.db', 'files', 'manifest.json'):
                archive.add(root / name, arcname=name)
    print(f'{output}: {output.stat().st_size:,} bytes; {len(paths)} attachments')


if __name__ == '__main__':
    project = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=project / 'data')
    parser.add_argument('--output', type=Path, default=project / 'fixtures/backend-test-data.tar.gz')
    args = parser.parse_args()
    package(args.data_dir, args.output)
