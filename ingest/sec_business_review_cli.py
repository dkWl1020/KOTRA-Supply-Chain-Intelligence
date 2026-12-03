"""Prepare source-preserving SEC Item 1 review copies from cleaned caches."""
import argparse
import json
from pathlib import Path
from ingest.sec_business_review import assess


def run(source, output):
    source, output = Path(source), Path(output)
    if not source.is_dir():
        raise FileNotFoundError(source)
    if source.resolve() == output.resolve():
        raise ValueError('Review output must differ from input')
    output.mkdir(parents=True, exist_ok=True)
    items = []
    for path in sorted(source.glob('*.json')):
        record = json.loads(path.read_text(encoding='utf-8'))
        result = assess(record)
        review = dict(record)
        review.update(result)
        (output / path.name).write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding='utf-8')
        items.append({'cik': record.get('cik'), 'review_length': len(result['review_excerpt']),
                      'review_flags': result['review_flags'], 'status': result['review_status']})
    return {'processed': len(items), 'items': items, 'database_modified': False,
            'auto_approved': 0, 'note': 'Review copies only; verify against SEC filing before publication.'}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--cache-dir', default='runtime/company_official/sec_business_v3_review')
    p.add_argument('--output-dir', default='runtime/company_official/sec_business_v4_review')
    p.add_argument('--out', default='runtime/audits/phase_10j_review.json')
    a = p.parse_args()
    result = run(a.cache_dir, a.output_dir)
    path = Path(a.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'processed': result['processed'], 'report': str(path)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
