"""Project-defined 13-industry scopes over official 2017 NAICS leaf codes."""
import csv
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def catalog(root=ROOT):
    root=Path(root)
    rules=json.loads((root/'data/industry_scopes_2017.json').read_text(encoding='utf8'))
    with (root/'data/naics_2017_leaf.csv').open(encoding='utf-8-sig',newline='') as f:
        codes=list(csv.DictReader(f))
    with (root/'data/industries.csv').open(encoding='utf-8-sig',newline='') as f:
        names={r['industry_id']:r['industry_name'] for r in csv.DictReader(f)}
    rows=[]
    for key,scope in rules['industries'].items():
        matched=[r for r in codes if any(r['code'].startswith(p) for p in scope['include'])
                 and not any(r['code'].startswith(p) for p in scope.get('exclude',[]))]
        rows.append({'id':key,'name':names[key],'codes':[r['code'] for r in matched],
                     'definitions':matched,'scope_note':scope['note'],
                     'include':scope['include'],'exclude':scope.get('exclude',[])})
    return {'rows':rows,'vintage':'2017','coverage':'complete_within_project_scopes',
            'source':rules['source'],'source_sha256':rules['source_sha256'],
            'official_leaf_count':len(codes),
            'note':'Project-defined scopes expanded over official codes; overlapping industries must not be summed. AI/photonic activity cannot be identified precisely by NAICS alone.'}
