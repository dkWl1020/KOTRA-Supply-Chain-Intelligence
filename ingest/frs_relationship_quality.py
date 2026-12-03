"""Read-only evidence-aware FRS relationship exploration.

Usage: python -m ingest.frs_relationship_quality --audit
       python -m ingest.frs_relationship_quality --query Micron --state ID
       python -m ingest.frs_relationship_quality --group-id FRS-NAME-...
"""
import argparse
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

REQUIRED = {'frs_national_facility', 'frs_organization_links', 'frs_organization_name_groups'}
ROLE = {
    'OWNER': 'owner_reported', 'LAND OWNER': 'owner_reported',
    'OPERATOR': 'operator_reported', 'OP': 'operator_reported',
    'OWNER/OPERATOR': 'owner_operator_reported',
    'PARENT COMPANY': 'parent_reported', 'PARENT COMPANY 1': 'parent_reported',
    'PARENT COMPANY 2': 'parent_reported', 'PARENT CORPORATION': 'parent_reported',
    'PARENT OWNER': 'parent_reported', 'PART PARENT OWNER': 'parent_reported',
    'JOINT PARENT COMPANY': 'parent_reported',
    'FORMER OWNER': 'former_owner_reported',
}


def _connect(path):
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(str(path))
    return sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)


def _check(db):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    missing = REQUIRED - tables
    if missing:
        raise ValueError('Missing tables: ' + ', '.join(sorted(missing)))


def _bounds(limit, offset):
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError('limit must be 1..200')
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError('offset must be nonnegative')


def _words(value):
    return re.findall(r'[A-Z0-9]+', (value or '').upper())


def relevance(name, query):
    """Whole-token match only: Micron does not match Omicron or Micronna."""
    words = _words(name)
    terms = _words(query)
    if not terms or not all(term in words for term in terms):
        return None
    normalized = ' '.join(words)
    target = ' '.join(terms)
    if normalized == target:
        return 0
    if words[:len(terms)] == terms:
        return 1
    return 2


def _role(affiliation):
    raw = (affiliation or '').strip().upper()
    return ROLE.get(raw, 'other_reported')


def search(database, query, state=None, role=None, limit=30, offset=0):
    _bounds(limit, offset)
    if not _words(query):
        raise ValueError('query required')
    if state is not None and (not re.fullmatch(r'[A-Za-z]{2}', state)):
        raise ValueError('state must be two letters')
    allowed = set(ROLE.values()) | {'other_reported'}
    if role is not None and role not in allowed:
        raise ValueError('unknown role')
    # Query SQL with token-aware filtering in Python; number of name groups is bounded
    # by the local dataset. Never return false-positive substring matches.
    results = []
    with closing(_connect(database)) as db:
        _check(db)
        groups = db.execute('SELECT group_id, display_name FROM frs_organization_name_groups').fetchall()
        for group_id, name in groups:
            rank = relevance(name, query)
            if rank is None:
                continue
            links = db.execute('''SELECT l.registry_id,l.affiliation_type,l.program_system,
                        f.primary_name,f.street,f.city,f.county,f.state,f.detail_url
                        FROM frs_organization_links l
                        JOIN frs_national_facility f ON f.registry_id=l.registry_id
                        WHERE l.group_id=?''', (group_id,)).fetchall()
            matches = [x for x in links if (state is None or x[7].upper() == state.upper())
                       and (role is None or _role(x[1]) == role)]
            if not matches:
                continue
            facilities = len({x[0] for x in matches})
            results.append((rank, -facilities, name, group_id, {
                'group_id': group_id, 'name': name, 'facilities': facilities,
                'relationship_rows': len(matches),
                'reported_roles': dict(sorted(Counter(_role(x[1]) for x in matches).items()))
            }))
    results.sort(key=lambda x: x[:4])
    return {'total': len(results), 'limit': limit, 'offset': offset,
            'rows': [x[4] for x in results[offset:offset+limit]],
            'note': 'Names are search groups; reported FRS relationships are not independently verified.'}


def group_evidence(database, group_id, limit=100, offset=0):
    _bounds(limit, offset)
    if not isinstance(group_id, str) or not group_id.startswith('FRS-NAME-'):
        raise ValueError('invalid group ID')
    with closing(_connect(database)) as db:
        _check(db)
        row = db.execute('SELECT display_name FROM frs_organization_name_groups WHERE group_id=?', (group_id,)).fetchone()
        if row is None:
            raise ValueError('unknown group')
        records = db.execute('''SELECT l.registry_id,l.original_name,l.affiliation_type,l.program_system,
                   l.source_archive_sha256,f.primary_name,f.street,f.city,f.county,f.state,f.detail_url
                   FROM frs_organization_links l JOIN frs_national_facility f
                   ON f.registry_id=l.registry_id WHERE l.group_id=?
                   ORDER BY f.state,f.primary_name,l.registry_id,l.affiliation_type''', (group_id,)).fetchall()
        out = []
        for r in records[offset:offset+limit]:
            out.append({'registry_id': r[0], 'reported_organization': r[1],
                        'affiliation_type': r[2], 'relationship_category': _role(r[2]),
                        'program_system': r[3], 'source_archive_sha256': r[4],
                        'facility_name': r[5], 'street': r[6], 'city': r[7],
                        'county': r[8], 'state': r[9], 'source_url': r[10]})
        return {'group_id': group_id, 'name': row[0], 'total_relationships': len(records),
                'distinct_facilities': len({r[0] for r in records}), 'rows': out,
                'note': 'Do not treat all related facilities as owned or operated by the group.'}


def audit(database, example_limit=20):
    _bounds(example_limit, 0)
    with closing(_connect(database)) as db:
        _check(db)
        types = Counter()
        unexpected = Counter()
        multi = 0
        for gid, in db.execute('SELECT group_id FROM frs_organization_name_groups'):
            roles = set()
            for (raw,) in db.execute('SELECT affiliation_type FROM frs_organization_links WHERE group_id=?', (gid,)):
                roles.add(_role(raw))
                types[_role(raw)] += 1
                if _role(raw) == 'other_reported':
                    unexpected[raw or '(blank)'] += 1
            if len(roles) > 1:
                multi += 1
        orphan = db.execute('''SELECT COUNT(*) FROM frs_organization_links l
            LEFT JOIN frs_national_facility f ON f.registry_id=l.registry_id
            LEFT JOIN frs_organization_name_groups g ON g.group_id=l.group_id
            WHERE f.registry_id IS NULL OR g.group_id IS NULL''').fetchone()[0]
    return {'status': 'ok' if orphan == 0 else 'issues_found', 'orphan_links': orphan,
            'role_counts': dict(sorted(types.items())),
            'groups_with_multiple_reported_role_categories': multi,
            'unclassified_affiliation_values': dict(unexpected.most_common(example_limit)),
            'note': 'Relationship types reflect FRS source records, not verified corporate ownership.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', type=Path, default=Path('runtime/epa_facility_candidates.sqlite'))
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--audit', action='store_true')
    mode.add_argument('--query')
    mode.add_argument('--group-id')
    p.add_argument('--state')
    p.add_argument('--role')
    p.add_argument('--limit', type=int, default=30)
    p.add_argument('--offset', type=int, default=0)
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    result = (audit(args.database) if args.audit else
              search(args.database, args.query, args.state, args.role, args.limit, args.offset)
              if args.query is not None else group_evidence(args.database, args.group_id, args.limit, args.offset))
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + '\n', encoding='utf-8')
    print(rendered)


if __name__ == '__main__':
    main()
