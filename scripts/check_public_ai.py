"""Smoke-test the public AI service from a separate machine, with no private credentials."""
import argparse
import json
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlsplit


def check(site,api_origin,output=None):
    started=time.monotonic();origin='https://dkwl1020.github.io'
    if site!='https://dkwl1020.github.io/KOTRA-Supply-Chain-Intelligence/':
        raise ValueError('Use the reviewed public site')
    if not api_origin.startswith('https://') or not (urlsplit(api_origin).hostname or '').endswith('.workers.dev'):
        raise ValueError('Use the configured HTTPS Worker')
    def call(path,body=None,token=None):
        headers={'Origin':origin,'User-Agent':'KOTRA-public-ai-smoke/1.0'}
        if body is not None:headers['Content-Type']='application/json'
        if token:headers['Authorization']='Bearer '+token
        request=Request(api_origin+path,data=json.dumps(body).encode()if body is not None else None,headers=headers)
        try:
            with urlopen(request,timeout=115)as response:
                assert response.status==200
                assert response.headers.get('Access-Control-Allow-Origin')==origin
                raw=response.read(500001);assert len(raw)<=500000
                return json.loads(raw)
        except HTTPError as exc:
            if path=='/api/admin/intake':raise
            try:
                failure=json.loads(exc.read(5000));message=str(failure.get('error','Public API error'))+' ['+str(failure.get('code')or'')+']'
            except (ValueError,TypeError):message='Public API error'
            raise RuntimeError('Public AI HTTP '+str(exc.code)+': '+str(message))from None
    with urlopen(site+'public-data.json',timeout=30)as response:dataset=json.load(response)
    capability=call('/v1/capabilities');assert capability['configured'] and capability['provider']=='gemini'
    issue_id='ISS-CHIPS-GUARDRAILS';analysis=dataset['risk']['analyses'][issue_id]
    session=call('/v1/session',{});assert session.get('token')
    answer=call('/v1/ask',{'issue_id':issue_id,'company_id':'','product_id':'',
        'input_sha256':analysis['input_sha256'],'question':'CHIPS 협약 당사자가 먼저 점검할 적용 조건과 대응 순서를 공식 근거로 정리해 주세요.'},session['token'])
    assert answer['status']=='completed';run=answer['result'];assert run['provider']=='gemini' and run['review_state']=='needs_review'
    assert run['input_sha256']==analysis['input_sha256']
    for key,source,id_key in [('findings','facts','claim_id'),('priorities','actions','action_id')]:
        assert run['result'][key]
        refs={r['id']:set(r['source_ids'])for r in analysis[source]}
        for row in run['result'][key]:
            assert row[id_key]in refs and row['evidence_ids'] and set(row['evidence_ids'])<=refs[row[id_key]]
    # Anonymous access cannot call administrative or local research write routes.
    try:call('/api/admin/intake',{})
    except HTTPError as exc:assert exc.code==404
    else:raise AssertionError('Unexpected administrative route')
    result={'status':'passed','public_https_only':True,'provider':run['provider'],'model':run['model'],
            'analysis_id':run['analysis_id'],'citations_validated':True,'admin_route_denied':True,
            'private_credentials_required':False,'elapsed_seconds':round(time.monotonic()-started,2)}
    if output:
        target=Path(output);target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site',default='https://dkwl1020.github.io/KOTRA-Supply-Chain-Intelligence/')
    parser.add_argument('--api-origin',required=True);parser.add_argument('--output')
    args=parser.parse_args();check(args.site,args.api_origin,args.output)
