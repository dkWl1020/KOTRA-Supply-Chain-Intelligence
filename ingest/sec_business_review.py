"""Read-only review preparation. No automatic approval or database changes."""
import re

PREFACE = re.compile(r'(?i)forward-looking statements|cautionary statement regarding')
BUSINESS = re.compile(r'(?im)^\s*(?:Overview|Our Business|General Development of Business|General)\s*$')


def assess(record):
    text = record.get('cleaned_excerpt') or record.get('excerpt') or ''
    flags = list(record.get('cleanup_flags') or record.get('extraction_flags') or [])
    start = 0
    if PREFACE.search(text[:1500]):
        matches = [m for m in BUSINESS.finditer(text) if 200 < m.start() < min(len(text), 12000)]
        if matches:
            start = matches[0].start()
            flags.append('preface_excluded_from_review_copy')
        else:
            flags.append('preface_boundary_unresolved')
    candidate = text[start:].strip()
    if len(candidate) < 500:
        flags.append('short_candidate')
    if len(candidate) > 100000:
        flags.append('long_candidate')
    if not record.get('filing_url', '').startswith('https://www.sec.gov/Archives/'):
        flags.append('missing_official_filing_url')
    if not re.fullmatch(r'[0-9a-f]{64}', record.get('source_sha256', '')):
        flags.append('missing_source_hash')
    if re.search(r'(?im)^\s*item\s+1a\b', candidate):
        flags.append('risk_heading_in_candidate')
    return {'review_excerpt': candidate, 'review_start_offset': start,
            'review_flags': sorted(set(flags)), 'review_status': 'pending_human_review'}
