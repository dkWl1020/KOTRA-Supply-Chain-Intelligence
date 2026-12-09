"""Allowlisted, hash-bound AI results for read-only public publication."""
import json
from pathlib import Path
from . import risk_ai
from .supply_chain_data import ROOT

DEFAULT_PATH=ROOT/'runtime/risk_ai_briefings.json'
QUESTION='공식 근거에서 확인된 변화와 공급망 조사상 의미를 구분하고, 적용 조건에 따른 대응 우선순위와 다음 확인 질문을 한국어로 정리하세요. 관계만으로 실제 피해·규제 적용·손실을 확정하지 마세요.'


def public_run(run, analysis):
    if not isinstance(run,dict) or run.get('engine')!='external_ai' or run.get('provider')!='gemini':
        raise ValueError('실제 Gemini 분석 결과만 게시할 수 있습니다.')
    if run.get('analysis_id')!=analysis['analysis_id'] or run.get('input_sha256')!=analysis['input_sha256']:
        raise ValueError('AI 브리핑과 현재 근거가 다릅니다. 현재 근거로 다시 생성하세요.')
    if run.get('review_state')!='needs_review' or run.get('prompt_version') not in {'risk-evidence-v2', risk_ai.PROMPT_VERSION}:
        raise ValueError('지원하지 않는 AI 결과 검토 상태/프롬프트입니다.')
    risk_ai.validate(run.get('result'),analysis)
    # Never publish arbitrary fields, user questions, request bodies, jobs or notebooks.
    return {k:run[k] for k in ('engine','provider','model','review_state','result','analysis_id','input_sha256','prompt_version','limitations')}


def bundle(analyses, path=DEFAULT_PATH):
    path=Path(path)
    if not path.is_file():return {}
    raw=json.loads(path.read_text(encoding='utf8'))
    if raw.get('schema_version')!=1 or not isinstance(raw.get('briefings'),dict):
        raise ValueError('AI 브리핑 파일 형식 오류')
    result={}
    for identifier, analysis in analyses.items():
        if identifier not in raw['briefings']:continue
        run=raw['briefings'][identifier]
        # Retain stale stored bytes, but never show a result bound to different evidence.
        if run.get('input_sha256')!=analysis['input_sha256']:continue
        result[identifier]=public_run(run,analysis)
    return result
