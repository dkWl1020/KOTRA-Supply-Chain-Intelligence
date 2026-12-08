"""Generate bounded public-evidence Gemini briefings. Run with python -m scripts.generate_risk_briefings."""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from api import risk_analysis, risk_briefings, risk_jobs


def generate(public_data, issues, output=risk_briefings.DEFAULT_PATH, limit=1):
    dataset=json.loads(Path(public_data).read_text(encoding='utf8'))
    if dataset.get('scope')!='reviewed_public_reference':raise ValueError('공개 검증 자료만 입력할 수 있습니다.')
    analyses=risk_analysis.bundle(dataset['catalog'])['analyses']
    if not issues or len(set(issues))!=len(issues) or not 1<=len(issues)<=limit<=8:
        raise ValueError('중복 없는 이슈 1~8개와 명시적 호출 상한이 필요합니다.')
    if any(i not in analyses for i in issues):raise ValueError('알 수 없는 이슈')
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    if output.exists():
        previous=output.read_bytes()
        backup=output.with_name(output.stem+'_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.json')
        backup.write_bytes(previous);record=json.loads(previous)
    else:record={'schema_version':1,'briefings':{}}
    for identifier in issues:
        analysis=analyses[identifier]
        job=risk_jobs.create(output.parent/'risk_ai_jobs.sqlite',analysis,risk_briefings.QUESTION,asynchronous=False)
        finished=risk_jobs.get(output.parent/'risk_ai_jobs.sqlite',job['id'])
        if finished['status']!='completed':raise ValueError(finished['error'] or 'AI 브리핑 생성 실패')
        run=risk_briefings.public_run(finished['result'],analysis)
        record['briefings'][identifier]=run
        temp=output.with_suffix('.tmp');temp.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8');os.replace(temp,output)
        print(json.dumps({'issue_id':identifier,'provider':run['provider'],'model':run['model'],'analysis_id':analysis['analysis_id'],'cached':job['cached'],'status':'validated'},ensure_ascii=False),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public-data',required=True)
    parser.add_argument('--issue',action='append',required=True)
    parser.add_argument('--limit',type=int,default=1)
    parser.add_argument('--output',default=str(risk_briefings.DEFAULT_PATH))
    args=parser.parse_args()
    try:generate(args.public_data,args.issue,args.output,args.limit)
    except (ValueError,OSError) as exc:parser.exit(1,str(exc)+'\n')
