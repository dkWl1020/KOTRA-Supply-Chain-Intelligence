"""Conservative SEC Item 1 formatting cleanup; preserves original cache records."""
import re

_PAGE_BREAK = re.compile(r'(?m)^\s*\d{1,3}\s*\n\s*Table of Contents\s*$')
_TOC_LINE = re.compile(r'(?m)^\s*Table of Contents\s*$')


def clean_excerpt(text):
    if not isinstance(text, str):
        raise TypeError('excerpt must be text')
    cleaned = _PAGE_BREAK.sub('', text)
    cleaned = _TOC_LINE.sub('', cleaned)
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned).strip()
    flags = []
    if re.search(r'(?i)forward-looking statements', cleaned[:1200]):
        flags.append('forward_looking_preface_review')
    if re.search(r'(?im)^\s*item\s+1a\b', cleaned):
        flags.append('risk_section_heading_review')
    return {'cleaned_excerpt': cleaned, 'cleanup_flags': flags,
            'original_length': len(text), 'cleaned_length': len(cleaned)}
