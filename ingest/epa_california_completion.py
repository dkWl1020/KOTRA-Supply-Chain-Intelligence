"""Complete Northern California EPA candidate collection by county.

Writes each county independently; reruns reuse only complete, validated outputs.
Curated data/ is never changed. A combined CSV is created only if all counties
were fully retrieved. Use --force to refresh saved counties.
"""
import argparse
import csv
import json
from pathlib import Path

from ingest.epa_batch_candidates import _atomic_write, _write_csv
from ingest.epa_facility_candidates import FIELDS, NORTH_CA, collect


def _valid_cache(csv_path, meta_path, county, manufacturing_only):
    if not csv_path.is_file() or not meta_path.is_file():
        return False
    try:
        meta = json.loads(meta_path.read_text(encoding='utf-8'))
        if (meta.get('county_fips') != county or meta.get('manufacturing_only') is not manufacturing_only
                or meta.get('truncated') is not False):
            return False
        with csv_path.open(encoding='utf-8', newline='') as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != FIELDS:
                return False
            ids = [r['candidate_id'] for r in reader]
        return len(ids) == len(set(ids)) == meta.get('candidates')
    except (OSError, ValueError, KeyError, TypeError):
        return False


def run(*, output_dir=Path('runtime/epa_candidates'), manufacturing_only=True,
        max_records=100000, page_size=500, force=False, counties=None, collector=collect):
    if not isinstance(max_records, int) or isinstance(max_records, bool) or not 1 <= max_records <= 100000:
        raise ValueError('Invalid max_records')
    if not isinstance(page_size, int) or isinstance(page_size, bool) or not 1 <= page_size <= 1000:
        raise ValueError('Invalid page_size')
    counties = sorted(NORTH_CA) if counties is None else list(counties)
    if not counties or len(set(counties)) != len(counties) or any(c not in NORTH_CA for c in counties):
        raise ValueError('Invalid county list')
    directory = Path(output_dir).resolve()
    curated = (Path.cwd() / 'data').resolve()
    if directory == curated or curated in directory.parents:
        raise ValueError('Cannot write into curated data/')
    mode = 'manufacturing' if manufacturing_only else 'all'
    county_dir = directory / ('ca_counties_' + mode)
    results = []
    for county in counties:
        fips = '06' + county
        csv_path = county_dir / (fips + '.csv')
        meta_path = county_dir / (fips + '.json')
        if not force and _valid_cache(csv_path, meta_path, fips, manufacturing_only):
            results.append({'county_fips': fips, 'status': 'skipped_complete'})
            continue
        try:
            item = collector(state='CA', county_fips=fips, max_records=max_records,
                             page_size=page_size, manufacturing_only=manufacturing_only)
            rows = item['rows']
            if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
                raise ValueError('Invalid collector rows')
            ids = [r['candidate_id'] for r in rows]
            if len(ids) != len(set(ids)):
                raise ValueError('Duplicate candidate IDs')
            metadata = {'county_fips': fips, 'manufacturing_only': manufacturing_only,
                        'candidates': len(rows), 'total_matches': item['total_matches'],
                        'fetched_features': item['fetched_features'], 'truncated': item['truncated'],
                        'retrieved_at': item['retrieved_at'], 'source': item['source']}
            _atomic_write(csv_path, lambda f: _write_csv(f, rows))
            _atomic_write(meta_path, lambda f: json.dump(metadata, f, indent=2))
            results.append({'county_fips': fips, 'status': 'partial' if item['truncated'] else 'collected',
                            'candidates': len(rows)})
        except (ValueError, OSError, KeyError) as exc:
            results.append({'county_fips': fips, 'status': 'failed', 'error': str(exc)[:200]})
    complete = all(_valid_cache(county_dir / ('06' + c + '.csv'),
                                county_dir / ('06' + c + '.json'), '06' + c, manufacturing_only)
                   for c in counties)
    # Only publish the full-region CSV for a full 48-county run.
    combined = directory / ('epa_ca_' + mode + '_complete.csv')
    if complete and set(counties) == NORTH_CA:
        unique = {}
        for county in counties:
            with (county_dir / ('06' + county + '.csv')).open(encoding='utf-8', newline='') as stream:
                for row in csv.DictReader(stream):
                    unique.setdefault(row['candidate_id'], row)
        _atomic_write(combined, lambda f: _write_csv(f, list(unique.values())))
    return {'counties': len(counties), 'complete': complete,
            'all_48_complete': complete and set(counties) == NORTH_CA,
            'combined_csv': str(combined) if complete and set(counties) == NORTH_CA else None,
            'results': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=Path('runtime/epa_candidates'))
    parser.add_argument('--max-records', type=int, default=100000)
    parser.add_argument('--page-size', type=int, default=500)
    parser.add_argument('--manufacturing-only', action='store_true')
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    print(json.dumps(run(output_dir=args.output_dir, max_records=args.max_records,
                         page_size=args.page_size, manufacturing_only=args.manufacturing_only,
                         force=args.force), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
