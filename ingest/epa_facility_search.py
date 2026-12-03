"""Read-only search and conservative curated-name matching for staged EPA facilities.

No manufacturing or ownership claims are inferred from name similarity.
"""
import argparse
import csv
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

REGIONS = {'US-WA','US-OR','US-ID','US-WY','US-MT','US-AK','US-CA-NORTH'}


def normalize_name(value):
    return ' '.join(re.findall(r'[a-z0-9]+', (value or '').casefold()))


def curated_names(data_dir):
    result = {}
    for filename, id_key, name_key, kind in (
        ('companies.csv','company_id','name_en','company'),
        ('facilities.csv','facility_id','facility_name','facility')):
        with (Path(data_dir) / filename).open(encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f):
                key = normalize_name(row.get(name_key))
                if key:
                    result.setdefault(key, []).append({'kind':kind, 'id':row[id_key], 'name':row[name_key]})
    return result


def search(database, *, region=None, query='', limit=100, offset=0, data_dir=None):
    if region is not None and region not in REGIONS:
        raise ValueError('Unknown region')
    if type(limit) is not int or not 1 <= limit <= 500 or type(offset) is not int or offset < 0:
        raise ValueError('Invalid pagination')
    if not Path(database).is_file():
        raise FileNotFoundError(str(database))
    conditions = []
    params = []
    if region:
        conditions.append('region_id = ?')
        params.append(region)
    if query:
        # Escape LIKE wildcards; avoid treating user input as a SQL pattern.
        escaped = query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        conditions.append("name LIKE ? ESCAPE '\\'")
        params.append('%' + escaped + '%')
    where = (' WHERE ' + ' AND '.join(conditions)) if conditions else ''
    with closing(sqlite3.connect(f'file:{Path(database).resolve().as_posix()}?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        total = db.execute('SELECT COUNT(*) FROM epa_facility_candidates' + where, params).fetchone()[0]
        rows = [dict(r) for r in db.execute('''SELECT candidate_id,name,region_id,latitude,longitude,address,
            source_url,status,manufacturing_confirmed FROM epa_facility_candidates''' + where +
            ' ORDER BY region_id, name, candidate_id LIMIT ? OFFSET ?', [*params, limit, offset])]
    index = curated_names(data_dir) if data_dir else {}
    for row in rows:
        row['possible_curated_matches'] = index.get(normalize_name(row['name']), [])
        row['match_method'] = 'normalized_exact_name' if row['possible_curated_matches'] else None
        row['match_verified'] = False
        row['manufacturing_verified'] = False
    return {'total':total,'limit':limit,'offset':offset,'rows':rows,
            'note':'EPA listing is not proof of manufacturing, operator, ownership or supply-chain links. Name matches are suggestions.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',type=Path,default=Path('runtime/epa_facility_candidates.sqlite'))
    parser.add_argument('--data-dir',type=Path,default=Path('data'))
    parser.add_argument('--region',choices=sorted(REGIONS))
    parser.add_argument('--query',default='')
    parser.add_argument('--limit',type=int,default=100)
    parser.add_argument('--offset',type=int,default=0)
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    result = search(args.database,region=args.region,query=args.query,limit=args.limit,
                    offset=args.offset,data_dir=args.data_dir)
    content = json.dumps(result,ensure_ascii=False,indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(content+'\n',encoding='utf-8')
        print(f'Report saved: {args.output}')
    else:
        print(content)


if __name__ == '__main__':
    main()
