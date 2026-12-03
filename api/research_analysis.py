"""Local, source-bound research retrieval. Does not simulate an external LLM."""
import json
from contextlib import closing
from pathlib import Path
from .workspace_data import open_readonly

def analyze(path,data):
 question=data.get('question','');ids=data.get('item_ids',[])
 if not isinstance(question,str)or not 1<=len(question.strip())<=4000 or not isinstance(ids,list)or not 1<=len(ids)<=50 or any(not isinstance(k,str)or len(k)!=32 for k in ids):raise ValueError('질문과 저장 근거 1~50개를 선택하세요.')
 if not Path(path).is_file():raise ValueError('저장된 근거가 없습니다.')
 with closing(open_readonly(path))as db:
  rows=[dict(r)for r in db.execute('SELECT * FROM research_items WHERE deleted=0 AND id IN ('+','.join('?'for _ in ids)+')',ids)]
 if len(rows)!=len(set(ids)):raise ValueError('선택 근거가 변경되었습니다. 목록을 새로 여세요.')
 sections=[]
 for row in rows:
  snap=json.loads(row['snapshot_json']);edges=[snap]if row['kind']=='sc_relationship'else snap.get('relationships',[])
  names=snap.get('company_names',{});facts=[]
  if row['kind']=='sc_issue':
   facts=[{'text':fact['text'],'citations':fact['sources']} for fact in snap.get('facts',[])]
  for edge in edges:
   facts.append({'text':names.get(edge['from'],edge['from'])+' → '+names.get(edge['to'],edge['to'])+' · '+edge.get('type_name',edge.get('type',''))+' · '+edge.get('product',''),'citations':edge.get('evidence',[])})
  if not facts:
   text=snap.get('description')or snap.get('product_name')or snap.get('name')or row['title']
   facts=[{'text':str(text)[:1800],'citations':[{'url':u,'title':row['title']}for u in json.loads(row['source_urls_json'])]}]
  sections.append({'title':row['title'],'facts':facts,'note':row['note']})
 subjects=[s['title']for s in sections if s['title'] in question]
 if subjects:
  sections=[s for s in sections if any(subject in s['title']or any(subject in fact['text']for fact in s['facts'])for subject in subjects)]
  for section in sections:
   matching=[fact for fact in section['facts']if any(subject in fact['text']for subject in subjects)]
   if matching:section['facts']=matching
 return {'engine':'local-evidence-retrieval-v1','question':question.strip(),'sections':sections,'matched_subjects':subjects,'scope':'선택한 저장 근거에서 질문에 명시한 대상의 사실과 인용을 정리했습니다.'if subjects else '선택한 저장 근거의 사실과 인용을 정리했습니다. 외부 AI 추론·새로운 거래 확인 결과가 아닙니다.'}
