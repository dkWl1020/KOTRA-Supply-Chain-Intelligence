"""Safely refresh existing Registry IDs from a locally supplied EPA FRS national ZIP.

No guessed download URL, no name-based ownership matching, no automatic new facilities.
"""
import argparse
import json
import sqlite3
import zipfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from ingest import frs_national_combined, phase11a_frs_enrichment, phase11e_frs_evidence_backfill


def _count(db, table):
    with closing(sqlite3.connect(db)) as conn:
        return conn.execute('SELECT COUNT(*) FROM "' + table + '"').fetchone()[0]


def _verify_archive(path):
    if not path.is_file() or not zipfile.is_zipfile(path):
        raise FileNotFoundError('Official FRS national_combined.zip not found: ' + str(path))
    with zipfile.ZipFile(path) as archive:
        names = {Path(name.replace('\\', '/')).name.upper() for name in archive.namelist()}
        missing = sorted(set(frs_national_combined.TABLES) - names)
        if missing:
            raise ValueError('Incomplete FRS archive; missing: ' + ', '.join(missing))


def _backup(db, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(destination)
    with closing(sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True)) as src:
        with closing(sqlite3.connect(destination)) as dst:
            src.backup(dst)
            if dst.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise RuntimeError('Backup failed integrity check')


def run(archive, database, report, *, apply=False, backup_dir=None):
    archive, database, report = Path(archive).resolve(), Path(database).resolve(), Path(report).resolve()
    if not database.is_file():
        raise FileNotFoundError(database)
    _verify_archive(archive)
    before = {name: _count(database, name) for name in ('frs_national_facility', 'frs_national_related', 'frs_facility_enrichment')}
    preview = frs_national_combined.run(archive, database, apply=False)
    if preview['unmatched_registry_ids'] or preview['matched_facilities'] != before['frs_national_facility']:
        raise ValueError('Archive does not cover every existing Registry ID; refusing partial refresh')
    result = {'mode': 'apply' if apply else 'dry_run', 'archive': str(archive), 'source_sha256': frs_national_combined._hash_file(archive), 'before': before, 'preview': preview}
    if apply:
        directory = Path(backup_dir).resolve() if backup_dir else database.parent / 'backups'
        backup = directory / ('phase_11g_before_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f') + '.sqlite')
        _backup(database, backup)
        result['backup'] = str(backup)
        result['import'] = frs_national_combined.run(archive, database, apply=True)
        result['classification'] = phase11a_frs_enrichment.run(database, apply=True)
        result['evidence'] = phase11e_frs_evidence_backfill.run(database, apply=True)
        with closing(sqlite3.connect(database)) as conn:
            check = conn.execute('PRAGMA quick_check').fetchone()[0]
        if check != 'ok':
            raise RuntimeError('Database integrity check failed; restore from backup ' + str(backup))
        result['after'] = {name: _count(database, name) for name in before}
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--zip', default='runtime/frs_raw/national_combined.zip')
    parser.add_argument('--db', default='runtime/epa_facility_candidates.sqlite')
    parser.add_argument('--out', required=True)
    parser.add_argument('--backup-dir', default='runtime/backups')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    result = run(args.zip, args.db, args.out, apply=args.apply, backup_dir=args.backup_dir)
    print(json.dumps({'mode': result['mode'], 'matched': result['preview']['matched_facilities'], 'report': args.out, 'backup': result.get('backup')}, ensure_ascii=False))

if __name__ == '__main__':
    main()
