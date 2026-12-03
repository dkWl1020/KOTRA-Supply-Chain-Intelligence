
"""Read-only evidence and reference audit for curated company/facility CSVs.

Checks structural integrity, references, coordinates, and evidence metadata.
Does not verify the truth of external claims or supply-chain relationships.

Run:
    python -m ingest.company_facility_audit

    python -m ingest.company_facility_audit \
        --root . \
        --output runtime/company_facility_audit.json
"""

import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit


def _load(path, required):
    """Load a CSV file and validate its required columns."""
    if not path.is_file():
        raise FileNotFoundError(str(path))

    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []

        if len(fields) != len(set(fields)):
            raise ValueError(f"{path.name}: duplicate column names")

        missing = required - set(fields)
        if missing:
            raise ValueError(
                f"{path.name}: missing columns {sorted(missing)}"
            )

        rows = list(reader)

        for index, row in enumerate(rows, start=2):
            if None in row:
                raise ValueError(
                    f"{path.name}: extra columns at row {index}"
                )
            if any(value is None for value in row.values()):
                raise ValueError(
                    f"{path.name}: missing field at row {index}"
                )

        return rows


def _valid_url(value):
    """Check basic HTTP/HTTPS URL structure."""
    if not value:
        return False

    try:
        parsed = urlsplit(value.strip())
        return (
            parsed.scheme in {"http", "https"}
            and bool(parsed.hostname)
            and not any(c.isspace() for c in value)
        )
    except ValueError:
        return False


def _valid_coordinates(latitude, longitude):
    """Reject invalid, non-finite, or out-of-range coordinates."""
    try:
        lat = float(latitude)
        lon = float(longitude)
    except (ValueError, TypeError):
        return False

    return (
        math.isfinite(lat)
        and math.isfinite(lon)
        and -90 <= lat <= 90
        and -180 <= lon <= 180
    )


def _find_parent_cycles(parent_map):
    """Find cycles in the company parent-reference graph."""
    visited = set()
    cycles = []
    cycle_keys = set()

    for start in parent_map:
        if start in visited:
            continue

        path = []
        positions = {}
        current = start

        while current in parent_map and current not in visited:
            if current in positions:
                cycle = path[positions[current]:]
                key = tuple(sorted(cycle))

                if key not in cycle_keys:
                    cycle_keys.add(key)
                    cycles.append(cycle)
                break

            positions[current] = len(path)
            path.append(current)
            current = parent_map[current]

        visited.update(path)

    return cycles


def audit(root, example_limit=20):
    """Audit catalog structure without modifying source files."""
    if (
        not isinstance(example_limit, int)
        or isinstance(example_limit, bool)
        or not 1 <= example_limit <= 100
    ):
        raise ValueError("example_limit must be 1..100")

    data = Path(root) / "data"

    companies = _load(
        data / "companies.csv",
        {"company_id", "name_en", "website"}
    )

    facilities = _load(
        data / "facilities.csv",
        {
            "facility_id",
            "operator_company_id",
            "owner_company_id",
            "region_id",
            "latitude",
            "longitude",
            "coordinate_source",
        }
    )

    regions = _load(
        data / "regions.csv",
        {"region_id"}
    )

    sources = _load(
        data / "sources.csv",
        {"source_id"}
    )

    evidence = _load(
        data / "evidence.csv",
        {
            "record_type",
            "record_id",
            "source_id",
            "review_status",
        }
    )

    issues = []

    def flag(kind, row_id, detail=""):
        issues.append({
            "type": kind,
            "record_id": row_id,
            "detail": detail,
        })

    def check_ids(label, rows, field):
        counts = Counter(
            (row[field] or "").strip()
            for row in rows
        )

        for identifier, count in counts.items():
            if not identifier:
                flag(
                    f"{label}_missing_or_duplicate_id",
                    identifier,
                    str(count)
                )
            elif count > 1:
                flag(
                    f"{label}_missing_or_duplicate_id",
                    identifier,
                    str(count)
                )

        return set(counts) - {""}

    # Check primary identifiers.
    company_ids = check_ids(
        "company", companies, "company_id"
    )

    facility_ids = check_ids(
        "facility", facilities, "facility_id"
    )

    region_ids = check_ids(
        "region", regions, "region_id"
    )

    source_ids = check_ids(
        "source", sources, "source_id"
    )

    # Validate source metadata.
    for row in sources:
        sid = row["source_id"].strip()

        # Only validate URL fields that actually exist.
        for field in ("url", "source_url"):
            if field in row:
                value = row[field].strip()

                if value and not _valid_url(value):
                    flag(
                        "source_invalid_url",
                        sid,
                        f"{field}:{value}"
                    )

    # Validate companies and parent relationships.
    parent_map = {}

    for row in companies:
        cid = row["company_id"].strip()
        name = row["name_en"].strip()
        website = row["website"].strip()
        parent = row.get("parent_company_id", "").strip()

        if not name:
            flag("company_missing_name", cid)

        if website and not _valid_url(website):
            flag("company_invalid_website", cid)

        if parent:
            if parent not in company_ids:
                flag(
                    "company_unknown_parent",
                    cid,
                    parent
                )
            elif cid:
                parent_map[cid] = parent

    for cycle in _find_parent_cycles(parent_map):
        flag(
            "company_parent_cycle",
            cycle[0],
            " -> ".join(cycle + [cycle[0]])
        )

    # Validate facilities.
    for row in facilities:
        fid = row["facility_id"].strip()

        for field in (
            "operator_company_id",
            "owner_company_id"
        ):
            value = row[field].strip()

            if value and value not in company_ids:
                flag(
                    "facility_unknown_company",
                    fid,
                    f"{field}:{value}"
                )

        region = row["region_id"].strip()

        if region not in region_ids:
            flag(
                "facility_unknown_region",
                fid,
                region
            )

        lat = row["latitude"].strip()
        lon = row["longitude"].strip()

        if bool(lat) != bool(lon):
            flag("facility_partial_coordinates", fid)

        elif lat and not _valid_coordinates(lat, lon):
            flag("facility_invalid_coordinates", fid)

        coordinate_source = row["coordinate_source"].strip()

        if (
            coordinate_source
            and coordinate_source not in source_ids
        ):
            flag(
                "facility_unknown_coordinate_source",
                fid,
                coordinate_source
            )

    # Validate evidence references.
    evidenced = {
        "companies": set(),
        "facilities": set(),
    }

    valid_records = {
        "companies": company_ids,
        "facilities": facility_ids,
    }

    for row in evidence:
        kind = row["record_type"].strip()
        identifier = row["record_id"].strip()
        source_id = row["source_id"].strip()
        review_status = row["review_status"].strip()

        if kind not in evidenced:
            flag(
                "evidence_unknown_record_type",
                identifier,
                kind
            )
        else:
            evidenced[kind].add(identifier)

            if identifier not in valid_records[kind]:
                flag(
                    "evidence_unknown_record",
                    identifier,
                    kind
                )

        if source_id not in source_ids:
            flag(
                "evidence_unknown_source",
                identifier,
                source_id
            )

        if not review_status:
            flag(
                "evidence_missing_review_status",
                identifier
            )

    # Ensure every company and facility has evidence.
    for row in companies:
        cid = row["company_id"].strip()

        if cid and cid not in evidenced["companies"]:
            flag("company_without_evidence", cid)

    for row in facilities:
        fid = row["facility_id"].strip()

        if fid and fid not in evidenced["facilities"]:
            flag("facility_without_evidence", fid)

    issue_counts = Counter(
        issue["type"] for issue in issues
    )

    return {
        "status": (
            "issues_found"
            if issues
            else "structurally_clean"
        ),
        "counts": {
            "companies": len(companies),
            "facilities": len(facilities),
            "regions": len(regions),
            "sources": len(sources),
            "evidence": len(evidence),
        },
        "issue_counts": dict(sorted(issue_counts.items())),
        "issue_total": len(issues),
        "examples": issues[:example_limit],
        "note": (
            "Read-only structural audit. "
            "Evidence presence does not verify external claims, "
            "source accuracy, or supply-chain relationships."
        ),
    }


def main():
    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1]
    )

    parser.add_argument(
        "--output",
        type=Path
    )

    parser.add_argument(
        "--example-limit",
        type=int,
        default=20
    )

    args = parser.parse_args()

    report = audit(
        args.root,
        example_limit=args.example_limit
    )

    result = json.dumps(
        report,
        ensure_ascii=False,
        indent=2
    )

    if args.output:
        args.output.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        args.output.write_text(
            result + "\n",
            encoding="utf-8"
        )

        print(f"Report saved: {args.output}")

    else:
        print(result)


if __name__ == "__main__":
    main()
