"""Read existing SEC pilot cache and write non-publishable cleaned copies."""
import argparse
import json
from pathlib import Path
from ingest.sec_excerpt_cleanup import clean_excerpt


def run(source, output):
    source, output = Path(source), Path(output)
    if source.resolve() == output.resolve():
        raise ValueError('Output must differ from input cache')
    output.mkdir(parents=True, exist_ok=True)
    items = []
    for path in sorted(source.glob('*.json')):
        record = json.loads(path.read_text(encoding='utf-8'))
        result = clean_excerpt(record.get('excerpt', ''))
        updated = dict(record)
        updated.update(result)
        updated['cleanup_status'] = 'pending_review'
        dest = output / path.name
        dest.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding='utf-8')
        items.append({'cik': record.get('cik'), 'original_length': result['original_length'],
                      'cleaned_length': result['cleaned_length'], 'flags': result['cleanup_flags'],
                      'status': 'pending_review'})
    return {'processed': len(items), 'items': items, 'database_modified': False,
            'note': 'Formatting cleanup only. No identity or content approval.'}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--cache-dir', default='runtime/company_official/sec_business_v2')
    p.add_argument('--output-dir', default='runtime/company_official/sec_business_v3_review')
    p.add_argument('--out', default='runtime/audits/phase_10i_cleanup.json')
    a = p.parse_args()
    result = run(a.cache_dir, a.output_dir)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
