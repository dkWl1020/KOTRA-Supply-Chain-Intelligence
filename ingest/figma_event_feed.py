"""Read-only, source-linked historical event feed for the Figma dashboard."""
import csv
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"


def _rows(filename):
    path = DATA / filename
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def events(region="", limit=100, query="", event_type="", industry=""):
    """Historical event search; industry refers only to explicit event_impacts links."""
    if region and region not in {"US-WA", "US-OR", "US-ID", "US-WY", "US-MT", "US-AK", "US-CA-NORTH"}:
        raise ValueError("Unknown region")
    limit = int(limit)
    if not 1 <= limit <= 200:
        raise ValueError("limit must be 1..200")
    query = str(query).strip().casefold()
    event_type = str(event_type).strip()
    industry = str(industry).strip()
    if len(query) > 120 or len(event_type) > 80 or len(industry) > 80:
        raise ValueError("Filter too long")
    impacts = {}
    for impact in _rows("event_impacts.csv"):
        impacts.setdefault(impact.get("event_id", ""), []).append(impact)
    sources = {r["source_id"]: r for r in _rows("sources.csv")}
    evidence = {}
    for r in _rows("evidence.csv"):
        if r.get("record_type") == "events":
            s = sources.get(r.get("source_id"), {})
            url = s.get("url", "")
            if url.startswith("https://"):
                evidence.setdefault(r.get("record_id"), []).append({"label": s.get("publisher") or "원문", "url": url})
    records = []
    for r in _rows("events.csv"):
        if region and r.get("location_ref") != region:
            continue
        linked = impacts.get(r.get("event_id", ""), [])
        if event_type and r.get("event_type") != event_type:
            continue
        if query and query not in " ".join([r.get("title", ""), r.get("description", ""), r.get("event_type", "")]).casefold():
            continue
        if industry and not any(i.get("target_type") == "industries" and i.get("target_id") == industry for i in linked):
            continue
        references = [{"type": i.get("target_type", ""), "id": i.get("target_id", ""),
                       "description": i.get("impact_description", ""),
                       "basis": i.get("assessment_basis", "")} for i in linked]
        records.append({"related": references, "id": r.get("event_id", ""), "title": r.get("title", ""),
                        "description": r.get("description", ""), "type": r.get("event_type", ""),
                        "region": r.get("location_ref", ""),
                        "date": r.get("occurred_at") or r.get("announced_at") or "",
                        "status": r.get("event_status", ""),
                        "sources": evidence.get(r.get("event_id"), [])[:4]})
    records.sort(key=lambda x: (x["date"], x["id"]), reverse=True)
    return {"total": len(records), "rows": records[:limit], "scope": "local historical/source snapshots; not live alerts", "filters": {"region": region, "query": query, "event_type": event_type, "industry": industry}}
