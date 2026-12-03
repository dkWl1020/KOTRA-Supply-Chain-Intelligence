"""Bounded directed graph of explicitly stored, evidence-backed relationships."""
from collections import deque
from contextlib import closing
from datetime import date
from .workspace_data import open_readonly


def network(path, company_id, hops=1, as_of=None):
    if type(hops) is not int or not 1 <= hops <= 3:
        raise ValueError('hops must be 1..3')
    as_of = as_of or date.today().isoformat()
    date.fromisoformat(as_of)
    with closing(open_readonly(path)) as db:
        companies = {r['company_id']: dict(r) for r in db.execute('SELECT * FROM companies WHERE COALESCE(is_demo,0)=0')}
        if company_id not in companies:
            raise ValueError('Unknown company')
        candidates = [dict(r) for r in db.execute('SELECT * FROM relationships WHERE record_basis IN (?,?,?)', ('reported_fact','verified','reported'))]
        evidence = {}
        for row in db.execute('''SELECT e.record_id,e.evidence_id,e.excerpt,e.support_type,s.url,s.title,s.retrieved_at
            FROM evidence e JOIN sources s ON s.source_id=e.source_id
            WHERE e.record_type IN ('relationships','relationship')'''):
            item = dict(row)
            if any(s in (item['support_type'] or '').lower() for s in ('synthetic','fixture','hypothesis')):
                continue
            if (item['url'] or '').startswith('https://'):
                evidence.setdefault(item['record_id'], []).append(item)
        edges = [e for e in candidates if e['from_company_id'] in companies and e['to_company_id'] in companies
                 and e['relationship_id'] in evidence and (not e.get('valid_from') or e['valid_from'][:10] <= as_of)
                 and (not e.get('valid_to') or e['valid_to'][:10] >= as_of)]
        queue, distance, selected = deque([company_id]), {company_id: 0}, {}
        while queue and len(distance) < 150 and len(selected) < 300:
            current = queue.popleft()
            if distance[current] >= hops:
                continue
            for edge in edges:
                if len(selected)>=300 or len(distance)>=150:
                    break
                if edge['from_company_id'] != current:
                    continue
                target = edge['to_company_id']
                selected[edge['relationship_id']] = dict(edge, evidence=evidence[edge['relationship_id']],
                    assertion_status='verified' if edge['record_basis']=='verified' else 'reported', hop=distance[current]+1)
                if target not in distance:
                    distance[target] = distance[current]+1
                    queue.append(target)
        return {'root': company_id, 'hops': hops, 'as_of': as_of,
                'nodes': [dict(id=key,name=companies[key].get('name_ko') or companies[key]['name_en'],hop=value) for key,value in distance.items()],
                'edges': list(selected.values()), 'excluded_without_current_evidence': len(candidates)-len(edges),
                'note': 'Stored directed relationships only. Reported evidence is not independently verified; graph reachability does not establish impact or shipments.'}
