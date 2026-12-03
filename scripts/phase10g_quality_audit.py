"""Read-only SEC 10-K excerpt quality triage. No approval or data modification."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3


def assess(record):
    excerpt = record.get("excerpt", "")
    if not isinstance(excerpt, str):
        excerpt = ""
    normalized = re.sub(r"\s+", " ", excerpt).strip()
    flags = []
    if not normalized:
        flags.append("empty_excerpt")
    if len(normalized) < 300:
        flags.append("short_excerpt")
    if len(normalized) >= 3950:
        flags.append("possibly_truncated")
    beginning = normalized[:900]
    if len(re.findall(r"(?i)\bitem\s+[1-9][a-z]?\b", beginning)) >= 3:
        flags.append("possible_table_of_contents")
    if re.search(r"(?i)\b(table of contents|index to financial statements)\b", beginning):
        flags.append("possible_table_of_contents")
    if re.search(r"(?i)\bitem\s+1a\s*[.:-]?\s*risk factors\b", beginning):
        flags.append("possible_wrong_section")
    if record.get("extraction_status") != "review_required":
        flags.append("unexpected_extraction_status")
    if not re.fullmatch(r"[0-9a-f]{64}", str(record.get("source_sha256", ""))):
        flags.append("invalid_source_hash")
    if not str(record.get("filing_url", "")).startswith("https://www.sec.gov/Archives/"):
        flags.append("unexpected_source_url")
    return {"cik": str(record.get("cik", "")), "filing_url": record.get("filing_url"),
            "excerpt_length": len(normalized), "flags": sorted(set(flags)),
            "decision": "manual_review_required"}


def audit(database, cache_dir):
    cache_dir = Path(cache_dir)
    items = []
    for path in sorted(cache_dir.glob("*.json")):
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
            item = assess(obj)
            if path.stem != item["cik"]:
                item["flags"].append("cache_filename_cik_mismatch")
            items.append(item)
        except (OSError, ValueError, TypeError):
            items.append({"cache_file": path.name, "flags": ["invalid_cache_json"], "decision": "manual_review_required"})
    uri = f"file:{Path(database).resolve().as_posix()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        pending = db.execute("SELECT COUNT(*) FROM company_sec_business_candidates WHERE review_status='pending'").fetchone()[0] if 'company_sec_business_candidates' in tables else None
    return {"mode": "read_only_quality_triage", "cache_records": len(items),
            "pending_db_candidates": pending, "flagged_records": sum(bool(x["flags"]) for x in items),
            "items": items, "limitations": ["Heuristic flags do not establish correctness.",
            "No original filing text is compared; human source review is mandatory.",
            "No collection, approval, or database writes are performed."]}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',default='runtime/epa_facility_candidates.sqlite')
    p.add_argument('--cache-dir',default='runtime/company_official/sec_business')
    p.add_argument('--out',default='runtime/audits/phase_10g_quality.json')
    args=p.parse_args()
    result=audit(args.db,args.cache_dir)
    out=Path(args.out);out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('cache_records','pending_db_candidates','flagged_records')},ensure_ascii=False))

if __name__=='__main__':main()
