"""Conservative four-level rule engine. Missing impact evidence stays unknown."""
from datetime import datetime,timezone


def assess(event,impact=None):
    impact=impact or {}
    result={'level':None,'score':None,'confidence':'insufficient','engine':'rules-v6-1','is_heuristic':True,
            'levels':['normal','watch','caution','alert'],'reason':'직접 영향의 검증 근거가 부족합니다.'}
    if event.get('is_replay') or event.get('ended_at') or event.get('historical'):
        return dict(result,reason='과거·종료·재연 사건은 현재 경보에서 제외합니다.')
    if not (impact.get('verified') is True and impact.get('evidence_ids') and impact.get('target_id')):
        return result
    severity=impact.get('severity')
    if type(severity)not in(int,float) or not 0<=severity<=1:return result
    if event.get('expires_at'):
        try:
            expiry=datetime.fromisoformat(event['expires_at'].replace('Z','+00:00'))
            if expiry.tzinfo is None or expiry<=datetime.now(timezone.utc):return dict(result,reason='만료되었거나 유효시점을 확인할 수 없습니다.')
        except ValueError:return result
    score=round(severity*100)
    level='alert'if score>=80 else'caution'if score>=50 else'watch'if score>=20 else'normal'
    return dict(result,level=level,score=score,confidence='verified_impact',reason='검증된 직접 영향의 심각도에 대한 휴리스틱입니다. 예측확률·공식 위험등급이 아닙니다.')
