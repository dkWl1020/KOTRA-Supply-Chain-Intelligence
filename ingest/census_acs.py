
"""Collect Census ACS 5-year county estimates with auditable provenance.

Supports single-year collection and historical backfill.
Uses CENSUS_API_KEY from the environment. Never stores credentials
in source URLs, logs, or provenance records.

Downloaded data remain unverified until reviewed.
"""

import argparse
import csv
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ingest.raw_import import ingest_file


STATES = {
    "WA": "53",
    "OR": "41",
    "ID": "16",
    "WY": "56",
    "MT": "30",
    "AK": "02",
    "CA": "06",
}

# Project boundary: 48 Northern California counties, including Bay Area.
# Operational definition: 58 CA counties minus the 10 counties assigned
# to the California Judicial Council Southern Region.
SOUTH_CA = {
    "025", "029", "037", "059", "065",
    "071", "073", "079", "083", "111",
}

CA_COUNTY_FIPS = {f"{i:03d}" for i in range(1, 116, 2)}
NORTH_CA = CA_COUNTY_FIPS - SOUTH_CA

BAY9 = {
    "001", "013", "041", "055", "075",
    "081", "085", "095", "097",
}

assert len(NORTH_CA) == 48 and BAY9 <= NORTH_CA

VARIABLES = {
    "population": "B01003_001E",
    "median_household_income": "B19013_001E",
}

MAX_RESPONSE = 8 * 1024 * 1024
FIRST_ACS5_YEAR = 2009

def get_census_api_key():
    """Read API key from environment or local .env file."""
    key = os.environ.get("CENSUS_API_KEY", "").strip()

    if not key:
        env_file = Path(__file__).resolve().parents[1] / ".env"

        if env_file.exists():
            for line in env_file.read_text(
                encoding="utf-8-sig"
            ).splitlines():
                line = line.strip()

                if line.startswith("CENSUS_API_KEY="):
                    key = (
                        line.split("=", 1)[1]
                        .strip()
                        .strip('"')
                        .strip("'")
                    )
                    break

    if not key:
        raise RuntimeError(
            "Census API key not found. "
            "Set CENSUS_API_KEY in .env or environment."
        )

    return key

def decode_census_response(payload, content_type=None):
    """Reject empty, HTML, and malformed Census responses."""
    if not payload or not payload.strip():
        raise ValueError("Empty Census API response")

    try:
        return json.loads(payload)
    except (ValueError, UnicodeDecodeError) as exc:
        sample = payload[:160].decode(
            "utf-8", errors="replace"
        )
        sample = re.sub(r"\s+", " ", sample).strip()

        # Avoid reflecting arbitrary server content that might contain
        # request parameters or credentials.
        if "Missing Key" in sample:
            detail = "Census API rejected the request: missing key"
        elif sample.lstrip().lower().startswith(("<html", "<!doctype")):
            detail = "Census API returned HTML instead of JSON"
        else:
            detail = "Census API returned invalid JSON"

        raise ValueError(
            f"{detail} (Content-Type: {content_type or 'unknown'})"
        ) from exc


def parse_response(payload, state, year):
    rows = decode_census_response(payload)

    expected = [
        "NAME",
        *VARIABLES.values(),
        "state",
        "county",
    ]

    if (
        not isinstance(rows, list)
        or not rows
        or rows[0] != expected
    ):
        raise ValueError("Unexpected Census response columns")

    seen = set()
    result = []

    for row in rows[1:]:
        if (
            not isinstance(row, list)
            or len(row) != len(expected)
            or row[3] != STATES[state]
            or not isinstance(row[4], str)
            or not row[4].isdigit()
            or len(row[4]) != 3
        ):
            raise ValueError("Invalid county row or state mismatch")

        fips = row[3] + row[4]

        if fips in seen:
            raise ValueError("Duplicate county FIPS")

        seen.add(fips)

        if state == "CA" and row[4] not in NORTH_CA:
            continue

        region = (
            "US-CA-NORTH"
            if state == "CA"
            else "US-" + state
        )

        record = {
            "year": year,
            "county_fips": fips,
            "county_name": row[0],
            "region_id": region,
        }

        for key, value in zip(VARIABLES, row[1:3]):
            try:
                number = int(value)
            except (ValueError, TypeError):
                number = None

            record[key] = (
                number
                if number is not None and number >= 0
                else ""
            )

        result.append(record)

    return sorted(
        result,
        key=lambda item: item["county_fips"],
    )


def collect(*, root, year=2024, states=None, opener=urlopen):
    """Collect one ACS5 release for the selected states."""
    current_year = datetime.now(timezone.utc).year

    if (
        not isinstance(year, int)
        or not FIRST_ACS5_YEAR <= year <= current_year
    ):
        raise ValueError(
            "Year must be between 2009 and the current year"
        )

    states = list(STATES) if states is None else list(states)

    if (
        not states
        or any(state not in STATES for state in states)
        or len(set(states)) != len(states)
    ):
        raise ValueError("Unknown or duplicate state")

    api_key = get_census_api_key()
    root = Path(root)
    outputs = []

    for state in states:
        public_params = {
            "get": ",".join(["NAME", *VARIABLES.values()]),
            "for": "county:*",
            "in": "state:" + STATES[state],
        }

        base_url = (
            f"https://api.census.gov/data/{year}/acs/acs5"
        )

        # Public URL is safe to persist as provenance.
        source_url = (
            f"{base_url}?{urlencode(public_params)}"
        )

        # Authenticated URL must never be persisted or printed.
        request_url = (
            f"{base_url}?"
            f"{urlencode({**public_params, 'key': api_key})}"
        )

        request = Request(
            request_url,
            headers={
                "User-Agent": "KOTRA-research-prototype/0.1",
                "Accept": "application/json",
            },
        )

        try:
            with opener(request, timeout=30) as response:
                headers = getattr(response, "headers", None)
                content_type = (
                    headers.get("Content-Type")
                    if headers is not None
                    else None
                )
                payload = response.read(MAX_RESPONSE + 1)
        except HTTPError as exc:
            # Preserve HTTP status without exposing the credentialed URL.
            raise HTTPError(
                source_url,
                exc.code,
                f"Census API HTTP {exc.code}",
                None,
                None,
            ) from None
        except URLError as exc:
            raise ValueError(
                f"Census API network request failed for "
                f"{year}/{state}"
            ) from None

        if len(payload) > MAX_RESPONSE:
            raise ValueError("Census response too large")

        try:
            records = parse_response(payload, state, year)
        except ValueError as exc:
            raise ValueError(
                f"{exc}; year={year}; state={state}; "
                f"source={source_url}; "
                f"Content-Type={content_type or 'unknown'}"
            ) from None

        if not records:
            raise ValueError("No matching county records")

        with tempfile.TemporaryDirectory() as temp:
            temp_path = Path(temp)

            raw = temp_path / f"acs5_{year}_{state}.json"
            raw.write_bytes(payload)

            raw_result = ingest_file(
                raw,
                root=root,
                source_id="CENSUS-ACS5",
                source_url=source_url,
                collected_at=datetime.now(
                    timezone.utc
                ).isoformat(),
            )

            normalized = (
                temp_path
                / f"acs5_{year}_{state}_counties.csv"
            )

            with normalized.open(
                "w",
                encoding="utf-8",
                newline="",
            ) as stream:
                writer = csv.DictWriter(
                    stream,
                    fieldnames=[
                        "year",
                        "county_fips",
                        "county_name",
                        "region_id",
                        *VARIABLES,
                    ],
                )
                writer.writeheader()
                writer.writerows(records)

            csv_result = ingest_file(
                normalized,
                root=root,
                source_id="CENSUS-ACS5-NORMALIZED",
                source_url=source_url,
            )

        outputs.append({
            "state": state,
            "year": year,
            "county_count": len(records),
            "raw": raw_result,
            "normalized": csv_result,
            "source_url": source_url,
        })

    return outputs


def collect_history(
    *,
    root,
    states=None,
    start_year=FIRST_ACS5_YEAR,
    end_year=None,
    opener=urlopen,
    collector=collect,
):
    """Backfill available releases, recording per-year outcomes."""
    current_year = datetime.now(timezone.utc).year

    if end_year is None:
        end_year = current_year

    if not (
        FIRST_ACS5_YEAR
        <= start_year
        <= end_year
        <= current_year
    ):
        raise ValueError("Invalid historical ACS5 year range")

    states = list(STATES) if states is None else list(states)

    if (
        not states
        or len(set(states)) != len(states)
        or any(state not in STATES for state in states)
    ):
        raise ValueError("Unknown or duplicate state")

    # Fail before starting a long batch if credentials are missing.
    if collector is collect:
        get_census_api_key()

    outcomes = []

    for year in range(start_year, end_year + 1):
        for state in states:
            try:
                result = collector(
                    root=root,
                    year=year,
                    states=[state],
                    opener=opener,
                )

                outcomes.append({
                    "year": year,
                    "state": state,
                    "status": "collected",
                    "county_count": result[0]["county_count"],
                })

            except HTTPError as exc:
                status = (
                    "unavailable"
                    if exc.code == 404
                    else "failed"
                )

                outcomes.append({
                    "year": year,
                    "state": state,
                    "status": status,
                    "error": f"HTTP {exc.code}",
                })

            except (
                URLError,
                TimeoutError,
                OSError,
                ValueError,
                json.JSONDecodeError,
            ) as exc:
                outcomes.append({
                    "year": year,
                    "state": state,
                    "status": "failed",
                    "error": (
                        f"{type(exc).__name__}: {exc}"
                    )[:300],
                })

    return outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )

    group = parser.add_mutually_exclusive_group()

    group.add_argument(
        "--year",
        type=int,
        default=None,
    )

    group.add_argument(
        "--all-years",
        action="store_true",
        help="Backfill available ACS5 releases from 2009",
    )

    parser.add_argument(
        "--start-year",
        type=int,
        default=FIRST_ACS5_YEAR,
    )

    parser.add_argument(
        "--end-year",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--states",
        nargs="+",
        choices=list(STATES),
    )

    args = parser.parse_args()

    if args.all_years:
        results = collect_history(
            root=args.root,
            states=args.states,
            start_year=args.start_year,
            end_year=args.end_year,
        )
    else:
        if (
            args.start_year != FIRST_ACS5_YEAR
            or args.end_year is not None
        ):
            parser.error(
                "--start-year/--end-year require --all-years"
            )

        results = collect(
            root=args.root,
            year=args.year or 2024,
            states=args.states,
        )

    print(json.dumps(
        results,
        ensure_ascii=False,
        indent=2,
    ))


if __name__ == "__main__":
    main()
