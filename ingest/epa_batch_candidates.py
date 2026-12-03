"""Collect EPA facility candidates for all seven KOTRA regions, without curating them.

Each state gets its own CSV and metadata JSON. Existing outputs are never silently
replaced; --force explicitly refreshes them. Truncated output remains labelled.
"""
import argparse
import csv
import json
import os
import tempfile
from pathlib import Path

from ingest.epa_facility_candidates import FIELDS, STATES, collect


def _atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='', dir=path.parent,
                                     prefix='.epa_', suffix='.tmp', delete=False) as f:
        temp = Path(f.name)
        try:
            content(f)
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def run(*, output_dir, states=None, max_records=10000, page_size=500,
        manufacturing_only=False, force=False, collector=collect):
    states = list(STATES) if states is None else list(states)
    if not states or len(states) != len(set(states)) or any(s not in STATES for s in states):
        raise ValueError('Invalid or duplicate state')
    if not isinstance(max_records, int) or isinstance(max_records, bool) or not 1 <= max_records <= 100000:
        raise ValueError('max_records must be 1..100000')
    if not isinstance(page_size, int) or isinstance(page_size, bool) or not 1 <= page_size <= 1000:
        raise ValueError('page_size must be 1..1000')
    directory = Path(output_dir).resolve()
    if directory == (Path.cwd() / 'data').resolve() or (Path.cwd() / 'data').resolve() in directory.parents:
        raise ValueError('Do not write candidates to curated data/')
    summary = []
    for state in states:
        stem = f'epa_{state.lower()}_{"manufacturing" if manufacturing_only else "all"}'
        csv_path = directory / (stem + '.csv')
        meta_path = directory / (stem + '.json')
        if not force and (csv_path.exists() or meta_path.exists()):
            if not csv_path.is_file() or not meta_path.is_file():
                raise ValueError(f'Incomplete prior output for {state}; inspect before --force')
            summary.append({'state': state, 'status': 'skipped_existing', 'csv': str(csv_path)})
            continue
        try:
            result = collector(state=state, max_records=max_records, page_size=page_size,
                               manufacturing_only=manufacturing_only)
            rows = result['rows']
            if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
                raise ValueError('Invalid collector rows')
            if len({r['candidate_id'] for r in rows}) != len(rows):
                raise ValueError('Duplicate candidate IDs')
            metadata = {key: result[key] for key in ('state', 'source', 'retrieved_at',
                        'total_matches', 'fetched_features', 'truncated', 'warning')}
            metadata['candidates'] = len(rows)
            metadata['manufacturing_only'] = manufacturing_only
            _atomic_write(csv_path, lambda f: _write_csv(f, rows))
            _atomic_write(meta_path, lambda f: json.dump(metadata, f, ensure_ascii=False, indent=2))
            summary.append({'state': state, 'status': 'collected', 'candidates': len(rows),
                            'truncated': result['truncated'], 'csv': str(csv_path)})
        except (ValueError, OSError, KeyError) as exc:
            summary.append({'state': state, 'status': 'failed', 'error_type': type(exc).__name__,
                            'error': str(exc)[:240]})
    return summary


def _write_csv(stream, rows):
    writer = csv.DictWriter(stream, fieldnames=FIELDS, extrasaction='ignore')
    writer.writeheader()
    writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--states', nargs='+', choices=list(STATES))
    parser.add_argument('--output-dir', type=Path, default=Path('runtime/epa_candidates'))
    parser.add_argument('--max-records', type=int, default=10000)
    parser.add_argument('--page-size', type=int, default=500)
    parser.add_argument('--manufacturing-only', action='store_true')
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    print(json.dumps(run(output_dir=args.output_dir, states=args.states,
                         max_records=args.max_records, page_size=args.page_size,
                         manufacturing_only=args.manufacturing_only, force=args.force),
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
