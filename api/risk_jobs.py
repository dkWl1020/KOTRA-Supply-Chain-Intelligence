"""Loopback-only AI jobs in a separate, backed-up SQLite store (schema v1)."""
import hashlib
import json
import sqlite3
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from . import risk_ai

_workers=ThreadPoolExecutor(max_workers=1,thread_name_prefix='risk-ai')
_write_lock=threading.RLock()
_recovered=set()


def _connect(path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        from .operations import backup
        target=path.parent/'backups'/(path.stem+'_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.sqlite')
        backup(path,target)
    db=sqlite3.connect(path,timeout=15)
    db.row_factory=sqlite3.Row
    db.executescript('''CREATE TABLE IF NOT EXISTS risk_ai_jobs(
      id TEXT PRIMARY KEY, cache_key TEXT NOT NULL, status TEXT NOT NULL,
      requested_at TEXT NOT NULL, request_day TEXT NOT NULL, analysis_json TEXT NOT NULL,
      question TEXT NOT NULL, result_json TEXT, error TEXT);
      CREATE INDEX IF NOT EXISTS risk_job_cache ON risk_ai_jobs(cache_key);
      PRAGMA user_version=1;''')
    return db


def get(path, identifier):
    if not Path(path).is_file():
        raise ValueError('분석 작업이 없습니다.')
    recover(path)
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.row_factory=sqlite3.Row
        row=db.execute('SELECT * FROM risk_ai_jobs WHERE id=?',(identifier,)).fetchone()
    if row is None:
        raise ValueError('분석 작업이 없습니다.')
    return {'id':row['id'],'status':row['status'],'requested_at':row['requested_at'],
            'analysis':json.loads(row['analysis_json']), 'result':json.loads(row['result_json']) if row['result_json'] else None,
            'error':row['error']}


def create(path, analysis, question, asynchronous=True, runner=None):
    config=risk_ai.capabilities()
    if not config['configured']:
        raise ValueError(config['message'])
    body=risk_ai.payload(analysis,question)
    recover(path)
    digest=hashlib.sha256(json.dumps({'analysis':analysis['input_sha256'],'question':question.strip(),'model':body['model'],'target':risk_ai.target()},sort_keys=True).encode()).hexdigest()
    now=datetime.now(timezone.utc);today=now.date().isoformat()
    with _write_lock, closing(_connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        existing=db.execute("SELECT id FROM risk_ai_jobs WHERE cache_key=? AND status IN ('queued','running','completed') ORDER BY requested_at DESC LIMIT 1",(digest,)).fetchone()
        if existing:
            return {'id':existing['id'],'cached':True}
        if db.execute('SELECT COUNT(*) FROM risk_ai_jobs WHERE request_day=?',(today,)).fetchone()[0]>=config['daily_call_limit']:
            raise ValueError('오늘의 AI 작업 상한에 도달했습니다. 실패 작업도 호출 예산에 포함합니다.')
        if db.execute("SELECT COUNT(*) FROM risk_ai_jobs WHERE status IN ('queued','running')").fetchone()[0]>=5:
            raise ValueError('분석 대기열이 가득 찼습니다.')
        identifier=uuid.uuid4().hex
        db.execute('INSERT INTO risk_ai_jobs VALUES(?,?,?,?,?,?,?,?,?)',(identifier,digest,'queued',now.isoformat(),today,json.dumps(analysis,ensure_ascii=False),question.strip(),None,None))
    if runner is None:
        request_target=risk_ai.target()
        runner=lambda a,q:risk_ai.run(a,q,expected_target=request_target)
    if asynchronous:
        _workers.submit(execute,path,identifier,runner)
    else:
        execute(path,identifier,runner)
    return {'id':identifier,'cached':False}


def execute(path, identifier, runner=None):
    with _write_lock, closing(_connect(path)) as db, db:
        db.execute("UPDATE risk_ai_jobs SET status='running' WHERE id=? AND status='queued'",(identifier,))
        if not db.execute('SELECT changes()').fetchone()[0]:
            return
    job=get(path,identifier)
    try:
        result=(runner or risk_ai.run)(job['analysis'],_question(path,identifier))
        status='completed';error=None
    except Exception as exc:
        result=None;status='failed';error=str(exc)[:500] if isinstance(exc,ValueError) else '분석 작업이 실패했습니다. 네트워크·모델 설정을 확인하세요.'
    with _write_lock, closing(_connect(path)) as db, db:
        db.execute('UPDATE risk_ai_jobs SET status=?,result_json=?,error=? WHERE id=?',(status,json.dumps(result,ensure_ascii=False) if result is not None else None,error,identifier))


def _question(path, identifier):
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        return db.execute('SELECT question FROM risk_ai_jobs WHERE id=?',(identifier,)).fetchone()[0]


def recover(path):
    key=str(Path(path).resolve())
    with _write_lock:
        if key in _recovered:
            return
        if Path(path).exists():
            with closing(_connect(path)) as db, db:
                db.execute("UPDATE risk_ai_jobs SET status='failed',error='서버가 재시작되어 작업이 중단됐습니다. 자동 재호출하지 않습니다.' WHERE status IN ('queued','running')")
        _recovered.add(key)
