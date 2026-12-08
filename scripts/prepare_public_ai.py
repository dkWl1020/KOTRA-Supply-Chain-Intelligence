"""Prepare an isolated Worker artifact from reviewed public data, never from private stores."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
from api.supply_chain_data import ROOT
from api import risk_ai


def prepare(public_data,output):
    source=Path(public_data);out=Path(output).resolve()
    if not out.is_relative_to(ROOT/'runtime'):
        raise ValueError('Worker artifacts must stay under ignored runtime/')
    data=json.loads(source.read_text(encoding='utf8'))
    if data.get('scope')!='reviewed_public_reference':raise ValueError('Reviewed public input required')
    record={'analyses':data['risk']['analyses'],'companies':[n['id']for n in data['catalog']['entities']],
            'products':[p['product_id']for p in data['catalog']['products']],
            'issue_products':{i['id']:i['product_ids']for i in data['investigation']['issues']}}
    record['version']=hashlib.sha256(json.dumps(record,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    raw=json.dumps(record,ensure_ascii=False,separators=(',',':')).encode()
    key=risk_ai.settings()['key']
    if key and key.encode()in raw:raise ValueError('Secret detected in Worker evidence')
    out.mkdir(parents=True,exist_ok=True)
    for name in ('core.mjs','worker.mjs','wrangler.jsonc'):shutil.copy2(ROOT/'deploy/public-ai'/name,out/name)
    shutil.copy2(ROOT/'schemas/risk_ai_response.json',out/'schema.json')
    (out/'evidence.json').write_bytes(raw)
    print(json.dumps({'artifact':str(out),'evidence_version':record['version'],'issues':len(record['analyses']),'private_db_included':False}),flush=True)
    return record


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public-data',required=True);parser.add_argument('--output',required=True)
    args=parser.parse_args();prepare(args.public_data,args.output)
