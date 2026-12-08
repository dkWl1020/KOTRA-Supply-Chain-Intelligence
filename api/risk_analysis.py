"""Source-bound issue assessment. Graph context never establishes causal damage."""
import hashlib
import json
from collections import deque
from datetime import date

from . import investigation
from .supply_chain_data import ROOT, SUPPLY_TYPES, catalog

ACTION_TYPES = {'official_guidance', 'official_required_if_applicable', 'analyst_recommended'}


def assess_issue(issue, data, company='', product='', as_of=None):
    when = date.fromisoformat(as_of) if as_of else date.today()
    names = {n['id']:n['name'] for n in data['entities']}
    if company and company not in names:
        raise ValueError('Unknown analysis company')
    if product and product not in {p['product_id'] for p in data['products']}:
        raise ValueError('Unknown analysis product')
    stamp = when.isoformat()
    # Context traversal is bidirectional and explicitly labelled. A causal risk
    # propagation would require facility/product/impact evidence not available here.
    edges = [e for e in data['relationships'] if e['type'] in SUPPLY_TYPES and e.get('evidence')
             and (not e.get('valid_from') or e['valid_from'][:10] <= stamp)
             and (not e.get('valid_to') or e['valid_to'][:10] >= stamp)
             and e['from'] in names and e['to'] in names]
    paths = {cid:[] for cid in issue.get('company_ids',[]) if cid in names}
    queue = deque(paths)
    while queue and len(paths) < 100:
        current = queue.popleft()
        if len(paths[current]) >= 3:
            continue
        for edge in edges:
            other = edge['to'] if edge['from'] == current else edge['from'] if edge['to'] == current else None
            if other and other not in paths:
                paths[other] = paths[current] + [edge]
                queue.append(other)
    selected = [company] if company else list(paths)[:24]
    context_paths = []
    for cid in selected:
        if cid not in paths:
            continue
        chain = paths[cid]
        context_paths.append({'company_id':cid,'company_name':names[cid], 'hops':len(chain),
            'edge_ids':[e['id'] for e in chain], 'edges':chain,
            'basis':'issue_subject' if not chain else 'relationship_context',
            'product_continuity_verified':False,'facility_impact_verified':False,
            'interpretation':'이슈 원문의 관련 기업이며 피해 확정을 뜻하지 않습니다.' if not chain
                             else '공식 기업 관계에 따른 조사 경로입니다. 동일 제품의 연속 이동·피해 전파는 미확인입니다.'})
    product_in_scope=not product or product in issue.get('product_ids',[])
    if not product_in_scope:
        context_paths=[]
    facts = []
    for index, fact in enumerate(issue['facts']):
        facts.append({'id':issue['id']+':fact:'+str(index),'text':fact['text'],
                      'source_ids':fact['source_ids'],'sources':fact['sources'],'kind':'verified_source_statement'})
    actions = []
    for index, original in enumerate(issue.get('actions',[])):
        kind = original.get('action_type',original.get('kind','analyst_recommended'))
        if kind not in ACTION_TYPES:
            raise ValueError('Unsupported response action type')
        actions.append(dict(original,id=original.get('id') or issue['id']+':action:'+str(index),
                            action_type=kind,applicability=original.get('applicability') or issue['scope_note']))
    historical = issue['status'] in ('historical','resolved')
    context = 'historical_reference' if historical else 'issue_subject' if company in issue.get('company_ids',[]) else 'relationship_context' if company in paths else 'sector_policy_context' if not company else 'no_verified_path'
    if not product_in_scope:
        context='outside_declared_product_scope'
    result = {'schema_version':1,'engine':'source-bound-rules-v2','issue_id':issue['id'], 'title':issue['title'],
        'as_of':stamp,'company_id':company,'product_id':product,'temporal_state':issue['status'],
        'impact_status':context,'product_scope_matched':product_in_scope,'risk_level':None,'severity':None,
        'confidence_basis':'공식 원문 진술과 공개 기업 관계의 추적 가능성. 직접 피해의 심각도·확률 평가는 아님.',
        'summary':issue.get('summary') or issue['facts'][0]['text'],
        'facts':facts,'actions':actions,'paths':context_paths,'sources':issue['articles'],
        'timeline':issue['timeline'],'scope_note':issue['scope_note'],
        'review_state':'reference_reviewed','gaps':['개별 기업·시설의 실제 공급 중단/납기·재고·금전 피해 자료는 미확보.',
           '규제 적용성은 원문 분류·역할·예외와 개별 거래 조건 대조가 필요.'],
        'alert_eligible':False,'historical_impacts':issue.get('documented_historical_impacts',[]),
        'semantics':'공식 사실 · 조사 연결 · 적용 조건 · 대응을 구분합니다. 미평가는 정상 등급이 아닙니다.'}
    digest=hashlib.sha256(json.dumps(result,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    result['analysis_id']='RA-'+digest[:24]
    result['input_sha256']=digest
    return result


def analyze(core_db, issue_id, company='', product='', root=ROOT, as_of=None, data=None):
    issue=next((i for i in investigation.load(root,as_of)['issues'] if i['id']==issue_id),None)
    if issue is None:
        raise ValueError('Unknown risk issue')
    return assess_issue(issue, data if data is not None else catalog(core_db,root), company, product, as_of)


def bundle(data, root=ROOT):
    issues=investigation.load(root)
    return {'as_of':issues['as_of'],'analyses':{i['id']:assess_issue(i,data) for i in issues['issues']},
            'engine':'source-bound-rules-v2','live_ai':False}
