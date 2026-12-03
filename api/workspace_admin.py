"""Source-preserving candidate intake. Promotion never touches operational catalogs."""
import csv
import hashlib
import io
import json
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from ingest.company_candidate_intake import review

SCHEMA='''CREATE TABLE IF NOT EXISTS intake_batches(
 sha256 TEXT PRIMARY KEY,filename TEXT NOT NULL,csv_text TEXT NOT NULL,review_json TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'preview',created_at TEXT NOT NULL,committed_at TEXT);
 CREATE TABLE IF NOT EXISTS intake_candidates(
 batch_sha256 TEXT NOT NULL,candidate_id TEXT NOT NULL,record_json TEXT NOT NULL,
 verification_status TEXT NOT NULL DEFAULT 'unverified',PRIMARY KEY(batch_sha256,candidate_id));'''


def connect(path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=15);db.row_factory=sqlite3.Row;db.executescript(SCHEMA);return db


def batches(path):
    if not Path(path).is_file():return {'rows':[]}
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True))as db:
        db.row_factory=sqlite3.Row
        return {'rows':[dict(r)for r in db.execute('SELECT sha256,filename,status FROM intake_batches ORDER BY created_at DESC LIMIT 100')]}


def preview(path,root,data):
    text=data.get('csv');filename=data.get('filename','candidates.csv')
    if not isinstance(text,str) or not 1<=len(text.encode('utf8'))<=1000000:raise ValueError('CSV 파일은 1 MB 이하이어야 합니다.')
    if not isinstance(filename,str) or len(filename)>200:raise ValueError('파일명 오류')
    records=list(csv.DictReader(io.StringIO(text.lstrip('\ufeff'))))
    if not 1<=len(records)<=1000:raise ValueError('한 번에 1–1000개 후보를 업로드하세요.')
    ids=[r.get('candidate_id')for r in records]
    if len(ids)!=len(set(ids)):raise ValueError('중복 candidate_id가 있습니다.')
    with tempfile.TemporaryDirectory()as t:
        source=Path(t)/'candidates.csv';source.write_text(text,encoding='utf8');result=review(Path(root),source,1000)
    digest=hashlib.sha256(text.encode('utf8')).hexdigest()
    with closing(connect(path))as db,db:
        db.execute('INSERT OR IGNORE INTO intake_batches(sha256,filename,csv_text,review_json,created_at)VALUES(?,?,?,?,?)',
            (digest,Path(filename).name,text,json.dumps(result,ensure_ascii=False),datetime.now(timezone.utc).isoformat()))
        state=db.execute('SELECT status FROM intake_batches WHERE sha256=?',(digest,)).fetchone()[0]
    return {'sha256':digest,'status':state,'review':result,'commit_allowed':result['schema_valid_count']==len(records),
            'note':'미검증 검토 대기열로만 저장합니다. 운영 기업·시설·거래 데이터에 자동 반영하지 않습니다.'}


def commit(path,data):
    key=data.get('sha256')
    if not isinstance(key,str) or len(key)!=64:raise ValueError('미리보기 식별자 오류')
    with closing(connect(path))as db,db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT * FROM intake_batches WHERE sha256=?',(key,)).fetchone()
        if not row:raise ValueError('미리보기가 없습니다.')
        review_result=json.loads(row['review_json'])
        if review_result['schema_valid_count']!=review_result['candidate_count']:raise ValueError('오류를 수정한 CSV로 다시 미리보기를 실행하세요.')
        records=list(csv.DictReader(io.StringIO(row['csv_text'].lstrip('\ufeff'))))
        for record in records:
            db.execute('INSERT OR IGNORE INTO intake_candidates(batch_sha256,candidate_id,record_json)VALUES(?,?,?)',
                       (key,record['candidate_id'],json.dumps(record,ensure_ascii=False)))
        db.execute("UPDATE intake_batches SET status='staged',committed_at=COALESCE(committed_at,?)WHERE sha256=?",(datetime.now(timezone.utc).isoformat(),key))
    return {'sha256':key,'status':'staged','candidate_count':len(records),'operational_records_changed':0,'verified_count':0}
