"""Loopback deployment preparation: optional role gates, audit, and safe backups."""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path

ROLES=('viewer','analyst','editor','approver','admin')
SESSIONS={}
PUBLIC_READ=('/api/supply-chain/','/api/dashboard/','/api/workspace/boundaries','/api/workspace/industries','/api/workspace/search','/api/workspace/facility','/api/workspace/issuer','/api/workspace/map',
 '/api/workspace/events','/api/workspace/event','/api/workspace/network','/api/supply-evidence','/api/catalog',
 '/api/regional-economy/','/api/census/','/api/economic/','/api/companies/','/api/epa/','/api/unified/','/api/industry/',
 '/api/platform/','/api/data/companies','/api/data/regions','/api/data/industries','/api/data/products')


def config():
    path=os.environ.get('KOTRA_ACCESS_FILE')
    if not path:return None
    value=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(value,dict) or not isinstance(value.get('credentials'),list):raise ValueError('Access policy configuration invalid')
    for item in value['credentials']:
        if item.get('role')not in ROLES or len(item.get('sha256',''))!=64:raise ValueError('Access policy credential invalid')
    return value


def login(token):
    policy=config()
    if policy is None:raise ValueError('Local single-operator mode does not require login')
    if not isinstance(token,str) or not 32<=len(token)<=200:raise ValueError('Invalid access token')
    digest=hashlib.sha256(token.encode()).hexdigest()
    for credential in policy['credentials']:
        if hmac.compare_digest(credential['sha256'],digest):
            session=secrets.token_urlsafe(32);SESSIONS[session]=(credential['role'],time.time()+8*3600)
            return session,credential['role']
    raise ValueError('Invalid access token')


def role(headers):
    policy=config()
    if policy is None:return 'admin'
    bearer=headers.get('Authorization','')
    if bearer.startswith('Bearer '):
        digest=hashlib.sha256(bearer[7:].encode()).hexdigest()
        for credential in policy['credentials']:
            if hmac.compare_digest(credential['sha256'],digest):return credential['role']
    cookies={}
    for part in headers.get('Cookie','').split(';'):
        if '='in part:
            key,value=part.strip().split('=',1);cookies[key]=value
    entry=SESSIONS.get(cookies.get('kotra_session',''))
    if entry and entry[1]>time.time():return entry[0]
    return None


def allowed(who,method,path):
    if who=='admin':return True
    if who not in ROLES:return False
    if '/admin/'in path or path.startswith('/api/ingest/') or path=='/api/refresh-alerts':return False
    if path.endswith('/review'):return who=='approver'
    if who=='viewer':return method=='GET' and any(path==p or(p.endswith('/')and path.startswith(p))for p in PUBLIC_READ)
    if method=='GET':return True
    return who in('analyst','editor','approver') and (path.startswith('/api/workspace/research/')or path.startswith('/api/reports')or path in('/api/analyze','/api/watchlists','/api/workspace/gemini')or path.startswith('/api/alerts/'))


def audit(path,who,method,route,status):
    # Do not record tokens, request bodies, search terms, or source content.
    if method=='GET' and status<400:return
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(path,timeout=5))as db,db:
        db.execute('CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY,at TEXT,role TEXT,method TEXT,route TEXT,status INTEGER)')
        db.execute('INSERT INTO audit_log(at,role,method,route,status)VALUES(?,?,?,?,?)',(datetime.now(timezone.utc).isoformat(),who or'anonymous',method,route.split('?')[0][:300],status))


def backup(source,destination):
    source=Path(source).resolve();destination=Path(destination).resolve()
    if not source.is_file():raise ValueError('Source database missing')
    if destination.exists():raise ValueError('Refusing to overwrite backup destination')
    destination.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True))as origin:
        if origin.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError('Source database check failed')
        with closing(sqlite3.connect(destination))as target:origin.backup(target)
    with closing(sqlite3.connect(destination.as_uri()+'?mode=ro',uri=True))as target:
        if target.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError('Backup database check failed')
        counts={name:target.execute('SELECT COUNT(*) FROM "'+name.replace('"','""')+'"').fetchone()[0]for(name,)in target.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    return {'source':str(source),'destination':str(destination),'quick_check':'ok','tables':counts}


def make_access_file(destination,credentials_file):
    destination=Path(destination);credentials_file=Path(credentials_file)
    if destination.exists() or credentials_file.exists():raise ValueError('Refusing to overwrite credentials')
    tokens={role:secrets.token_urlsafe(36)for role in ROLES}
    destination.parent.mkdir(parents=True,exist_ok=True);credentials_file.parent.mkdir(parents=True,exist_ok=True)
    destination.write_text(json.dumps({'credentials':[{'role':role,'sha256':hashlib.sha256(token.encode()).hexdigest()}for role,token in tokens.items()]},indent=2),encoding='utf8')
    credentials_file.write_text(json.dumps(tokens,indent=2),encoding='utf8')
    return {'policy_file':str(destination),'private_credentials_file':str(credentials_file),'tokens_printed':False}
