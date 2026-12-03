"""Safely synchronize geographic reference rows into an existing SQLite DB.

Dry-run is default. --apply creates a SQLite-consistent backup first.
Does not delete historical observations or change their geographic attribution.
"""
import argparse
import csv
import json
import sqlite3
from datetime import datetime, timezone
from contextlib import closing
from pathlib import Path

from api.store import connect, initialize, db_path
from ingest.census_acs import NORTH_CA, BAY9

ROOT = Path(__file__).resolve().parents[1]
CA_PARENT = 'US-CA-NORTH'
BAY_PARENT = 'US-CA-BAY9'


def load_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def reference_data(root):
    regions = load_csv(root / 'data' / 'regions.csv')
    memberships = load_csv(root / 'data' / 'region_memberships.csv')
    region_ids = [r['region_id'] for r in regions]
    membership_ids = [r['membership_id'] for r in memberships]
    if len(region_ids) != len(set(region_ids)) or len(membership_ids) != len(set(membership_ids)):
        raise ValueError('Duplicate geographic reference IDs')
    required = {'US-WA', 'US-OR', 'US-ID', 'US-WY', 'US-MT', 'US-AK', CA_PARENT, BAY_PARENT}
    if not required <= set(region_ids):
        raise ValueError('Missing required research regions')
    for r in regions:
        if r['parent_id'] and r['parent_id'] not in region_ids:
            raise ValueError('Unknown parent region')
    for m in memberships:
        if m['research_region_id'] not in region_ids or m['member_region_id'] not in region_ids:
            raise ValueError('Unknown membership region')
    ca = {m['member_region_id'][-3:] for m in memberships if m['research_region_id'] == CA_PARENT}
    bay = {m['member_region_id'][-3:] for m in memberships if m['research_region_id'] == BAY_PARENT}
    if ca != NORTH_CA or bay != BAY9:
        raise ValueError('CSV county membership differs from approved geographic mapping')
    return regions, memberships


def plan(db, root=ROOT):
    regions, memberships = reference_data(root)
    existing_regions = {r['region_id']: dict(r) for r in db.execute('SELECT * FROM regions')}
    existing_memberships = {r['membership_id']: dict(r) for r in db.execute('SELECT * FROM region_memberships')}
    desired_memberships = {m['membership_id']: m for m in memberships}
    obsolete = sorted(k for k, m in existing_memberships.items()
                      if m['research_region_id'] in (CA_PARENT, BAY_PARENT)
                      and k not in desired_memberships)
    changed_regions = [r for r in regions if any(existing_regions.get(r['region_id'], {}).get(k) != (v or None)
                                                  for k, v in r.items())]
    changed_memberships = [m for m in memberships if any(existing_memberships.get(m['membership_id'], {}).get(k) != (v or None)
                                                      for k, v in m.items())]
    return {'regions_to_upsert': len(changed_regions), 'memberships_to_upsert': len(changed_memberships),
            'obsolete_ca_memberships_to_remove': obsolete,
            'unrelated_memberships_preserved': True}, changed_regions, changed_memberships, obsolete


def sync(db_file=None, *, root=ROOT, apply=False, backup_dir=None):
    target = Path(db_file or db_path())
    if not target.is_file():
        raise FileNotFoundError('Existing DB required; initialize it before geographic sync')
    db = connect(target)
    try:
        initialize(db)
        summary, regions, memberships, obsolete = plan(db, root)
        summary['mode'] = 'apply' if apply else 'dry-run'
        if not apply:
            return summary
        backup_dir = Path(backup_dir) if backup_dir else target.parent / 'backups'
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        backup = backup_dir / f'{target.stem}.before_geo_sync.{stamp}.sqlite'
        with closing(sqlite3.connect(backup)) as destination:
            db.backup(destination)
        summary['backup'] = str(backup)
        try:
            db.execute('BEGIN')
            for r in regions:
                keys = list(r)
                db.execute('INSERT INTO regions (' + ','.join(keys) + ') VALUES (' + ','.join('?' for _ in keys) +
                           ') ON CONFLICT(region_id) DO UPDATE SET ' +
                           ','.join(k + '=excluded.' + k for k in keys if k != 'region_id'),
                           [r[k] or None for k in keys])
            for m in memberships:
                keys = list(m)
                db.execute('INSERT INTO region_memberships (' + ','.join(keys) + ') VALUES (' +
                           ','.join('?' for _ in keys) + ') ON CONFLICT(membership_id) DO UPDATE SET ' +
                           ','.join(k + '=excluded.' + k for k in keys if k != 'membership_id'),
                           [m[k] or None for k in keys])
            for membership_id in obsolete:
                db.execute('DELETE FROM region_memberships WHERE membership_id=?', (membership_id,))
            issues = list(db.execute('PRAGMA foreign_key_check'))
            if issues:
                raise ValueError('Foreign key violations: ' + repr(issues[:3]))
            db.commit()
        except Exception:
            db.rollback()
            raise
        summary['status'] = 'applied'
        return summary
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path)
    parser.add_argument('--apply', action='store_true', help='Write changes after backing up the DB')
    args = parser.parse_args()
    print(json.dumps(sync(args.db, apply=args.apply), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
