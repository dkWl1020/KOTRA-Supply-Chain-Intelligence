"""Archive official BEA regional GDP and BLS QCEW annual state data.

No published statistics are modified. Data are unverified raw inputs.
Run: python -m ingest.economic_history --source bls --year 2023
Run: python -m ingest.economic_history --source bea --year 2023
"""
import argparse
import csv
import io
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ingest.raw_import import ingest_file

# Six full states and CA (later county-filtered to the 48-county project region).
STATES = {'WA': '53', 'OR': '41', 'ID': '16', 'WY': '56',
          'MT': '30', 'AK': '02', 'CA': '06'}
MAX_BYTES = 20 * 1024 * 1024


def _bea_key(root):
    key = os.environ.get('BEA_API_KEY', '').strip()
    if not key:
        env_file = Path(root) / '.env'
        if env_file.is_file():
            for line in env_file.read_text(encoding='utf-8-sig').splitlines():
                if line.strip().startswith('BEA_API_KEY='):
                    key = line.split('=', 1)[1].strip().strip('"').strip("'")
                    break
    if not key:
        raise RuntimeError('BEA_API_KEY missing; set it in .env or environment')
    return key


def _download(request, opener):
    try:
        with opener(request, timeout=45) as response:
            payload = response.read(MAX_BYTES + 1)
    except HTTPError as exc:
        raise ValueError(f'Official source HTTP {exc.code}') from None
    except (URLError, TimeoutError) as exc:
        raise ValueError(f'Official source unavailable: {type(exc).__name__}') from None
    if not payload or len(payload) > MAX_BYTES:
        raise ValueError('Empty or oversized official source response')
    return payload


def _validate_bls(payload, area):
    try:
        text = payload.decode('utf-8-sig')
        reader = csv.DictReader(io.StringIO(text))
        fields = set(reader.fieldnames or [])
        required = {'area_fips', 'year', 'annual_avg_emplvl'}
        if not required <= fields:
            raise ValueError('Unexpected BLS QCEW CSV columns')
        count = 0
        for row in reader:
            if row['area_fips'] != area:
                raise ValueError('BLS response area mismatch')
            count += 1
        if not count:
            raise ValueError('Empty BLS QCEW CSV')
        return count
    except UnicodeError as exc:
        raise ValueError('Invalid BLS QCEW text encoding') from exc



def _validate_bea(payload, year, state):
    """Validate BEA Regional API data without exposing credentials."""
    try:
        data = json.loads(payload)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("BEA returned non-JSON content") from exc

    api = data.get("BEAAPI") if isinstance(data, dict) else None

    if not isinstance(api, dict):
        raise ValueError("Unexpected BEA API response structure")

    results = api.get("Results")

    if not isinstance(results, dict):
        raise ValueError("BEA Results missing or malformed")

    if "Error" in results:
        error = results["Error"]

        if isinstance(error, dict):
            code = error.get("APIErrorCode", "unknown")
            raise ValueError(f"BEA API error code: {code}")

        raise ValueError("BEA API returned an error")

    rows = results.get("Data")

    if not isinstance(rows, list) or not rows:
        raise ValueError("BEA returned no data")

    expected_fips = STATES[state] + "000"

    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid BEA data row")

        if str(row.get("TimePeriod")) != str(year):
            raise ValueError("BEA response year mismatch")

        if str(row.get("GeoFips", "")).zfill(5) != expected_fips:
            raise ValueError("BEA response geography mismatch")

    return len(rows)


def collect(*, root, source, year, states=None, opener=urlopen):
    root = Path(root).resolve()
    states = list(STATES) if states is None else list(states)
    if source not in {'bls', 'bea'}:
        raise ValueError('source must be bls or bea')
    if not states or len(set(states)) != len(states) or any(s not in STATES for s in states):
        raise ValueError('Invalid or duplicate state')
    if not isinstance(year, int) or year < 1990 or year > datetime.now(timezone.utc).year:
        raise ValueError('Invalid year')
    key = _bea_key(root) if source == 'bea' else None
    outputs = []
    for state in states:
        if source == 'bls':
            area = STATES[state] + '000'
            url = f'https://data.bls.gov/cew/data/api/{year}/a/area/{area}.csv'
            request = Request(url, headers={'User-Agent': 'KOTRA-research/1.0'})
        else:
            base = 'https://apps.bea.gov/api/data/'
            public = {'method': 'GetData', 'datasetname': 'Regional',
                      'TableName': 'CAGDP1', 'LineCode': '1',
                      'GeoFIPS': STATES[state] + '000', 'Year': str(year),
                      'ResultFormat': 'JSON'}
            url = base + '?' + urlencode(public)
            request = Request(base + '?' + urlencode({**public, 'UserID': key}),
                              headers={'User-Agent': 'KOTRA-research/1.0'})
        payload = _download(request, opener)
        count = (_validate_bls(payload, STATES[state] + '000') if source == 'bls'
                 else _validate_bea(payload, year, state))
        suffix = '.csv' if source == 'bls' else '.json'
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / f'{source}_{year}_{state}{suffix}'
            path.write_bytes(payload)
            stored = ingest_file(path, root=root, source_id='BLS-QCEW' if source == 'bls' else 'BEA-REGIONAL-GDP',
                                 source_url=url, collected_at=datetime.now(timezone.utc).isoformat())
        outputs.append({'source': source, 'year': year, 'state': state,
                        'rows': count, 'status': stored['status'], 'sha256': stored['sha256']})
    return outputs


def collect_history(*, root, source, start_year, end_year, states=None, collector=collect):
    if start_year > end_year or start_year < 1990 or end_year > datetime.now(timezone.utc).year:
        raise ValueError('Invalid historical range')
    results = []
    for year in range(start_year, end_year + 1):
        for state in (list(STATES) if states is None else states):
            try:
                results.extend(collector(root=root, source=source, year=year, states=[state]))
            except (ValueError, OSError, RuntimeError) as exc:
                # Avoid including request URLs or API credentials in diagnostics.
                results.append({'source': source, 'year': year, 'state': state,
                                'status': 'failed', 'error_type': type(exc).__name__})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--source', choices=['bea', 'bls'], required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--year', type=int)
    group.add_argument('--all-years', action='store_true')
    parser.add_argument('--start-year', type=int, default=1990)
    parser.add_argument('--end-year', type=int, default=datetime.now(timezone.utc).year)
    parser.add_argument('--states', nargs='+', choices=list(STATES))
    args = parser.parse_args()
    if args.all_years:
        result = collect_history(root=args.root, source=args.source,
                                 start_year=args.start_year, end_year=args.end_year, states=args.states)
    else:
        result = collect(root=args.root, source=args.source, year=args.year, states=args.states)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
