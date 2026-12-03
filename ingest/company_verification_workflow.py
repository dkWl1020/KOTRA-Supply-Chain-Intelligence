"""Human-reviewed SEC/FRS name candidate workflow; no automatic legal verification."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

DEFAULT_DB = Path('runtime/epa_facility_candidates.sqlite')
STATUSES = ('pending', 'approved', 'rejected', 'on_hold')


def connect(path, readonly=False):
    path = Path(path).resolve()
    if readonly:
        return sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    return sqlite3.connect(path)


def tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def require_base(db):
    required = {'company_sec_match_review', 'company_sec_issuers', 'frs_organization_name_groups'}
    if not required.issubset(tables(db)):
        raise ValueError('Missing SEC/FRS candidate tables; run earlier G1 imports')


def init(database=DEFAULT_DB):
    with closing(connect(database)) as db, db:
        require_base(db)
        db.execute('''CREATE TABLE IF NOT EXISTS company_sec_review_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_id TEXT NOT NULL, cik TEXT NOT NULL,
            previous_status TEXT NOT NULL, new_status TEXT NOT NULL,
            reviewer TEXT NOT NULL, reason TEXT NOT NULL,
            reviewed_at TEXT NOT NULL)''')
        db.execute('''CREATE INDEX IF NOT EXISTS idx_company_sec_review_history_pair
            ON company_sec_review_history(group_id,cik,id)''')
    return {'status':'ready', 'review_history_table':'company_sec_review_history'}


def queue(database=DEFAULT_DB, status='pending', limit=30, offset=0):
    if status not in (*STATUSES, 'all'):
        raise ValueError('Invalid review status')
    if not 1 <= limit <= 200 or offset < 0:
        raise ValueError('Invalid pagination')
    with closing(connect(database, True)) as db:
        require_base(db)
        clause = '' if status == 'all' else 'WHERE m.review_status=?'
        args = () if status == 'all' else (status,)
        total = db.execute('SELECT COUNT(*) FROM company_sec_match_review m '+clause,args).fetchone()[0]
        has_evidence = 'company_sec_profile_evidence' in tables(db)
        join = 'LEFT JOIN company_sec_profile_evidence e ON e.group_id=m.group_id AND e.cik=m.cik' if has_evidence else ''
        score = 'e.priority_score' if has_evidence else 'NULL'
        basis = 'e.match_basis' if has_evidence else 'NULL'
        rows = db.execute(f'''SELECT m.group_id,m.cik,g.display_name,i.official_name,
            m.review_status,m.match_basis,{score},{basis}
            FROM company_sec_match_review m
            JOIN frs_organization_name_groups g ON g.group_id=m.group_id
            JOIN company_sec_issuers i ON i.cik=m.cik {join} {clause}
            ORDER BY ({score}) IS NULL, {score} DESC, m.group_id,m.cik LIMIT ? OFFSET ?''', (*args,limit,offset)).fetchall()
    fields = ('group_id','cik','frs_name','sec_name','status','candidate_basis','priority_score','profile_basis')
    return {'total':total,'limit':limit,'offset':offset,'rows':[dict(zip(fields,r)) for r in rows],
            'note':'Candidate matches and priority scores are not legal identity verification.'}


def detail(database, group_id, cik):
    with closing(connect(database, True)) as db:
        require_base(db)
        row=db.execute('''SELECT m.group_id,m.cik,m.review_status,m.match_basis,
            g.display_name,i.official_name,i.ticker
            FROM company_sec_match_review m
            JOIN frs_organization_name_groups g ON g.group_id=m.group_id
            JOIN company_sec_issuers i ON i.cik=m.cik
            WHERE m.group_id=? AND m.cik=?''',(group_id,cik)).fetchone()
        if not row:
            raise ValueError('Candidate pair not found')
        profile = None
        evidence = None
        if 'company_sec_profiles' in tables(db):
            p=db.execute('SELECT profile_json,source_url,source_sha256 FROM company_sec_profiles WHERE cik=?',(cik,)).fetchone()
            if p:
                profile={'data':json.loads(p[0]),'source_url':p[1],'sha256':p[2]}
        if 'company_sec_profile_evidence' in tables(db):
            e=db.execute('SELECT priority_score,match_basis,source_url FROM company_sec_profile_evidence WHERE group_id=? AND cik=?',(group_id,cik)).fetchone()
            if e:
                evidence=dict(zip(('priority_score','match_basis','source_url'),e))
        history=[]
        if 'company_sec_review_history' in tables(db):
            history=[dict(zip(('previous_status','new_status','reviewer','reason','reviewed_at'),r))
                     for r in db.execute('''SELECT previous_status,new_status,reviewer,reason,reviewed_at
                     FROM company_sec_review_history WHERE group_id=? AND cik=? ORDER BY id''',(group_id,cik))]
    return {'group_id':row[0],'cik':row[1],'status':row[2],'candidate_basis':row[3],
            'frs_name':row[4],'sec_name':row[5],'ticker':row[6],
            'sec_profile':profile,'profile_evidence':evidence,'history':history,
            'note':'FRS reported affiliations are not proof of present ownership or legal identity.'}


def decide(database, group_id, cik, status, reviewer, reason, expected_status='pending'):
    if status not in STATUSES or expected_status not in STATUSES:
        raise ValueError('Invalid review status')
    if not reviewer or not reviewer.strip() or not reason or len(reason.strip()) < 15:
        raise ValueError('Reviewer and substantive reason (at least 15 characters) required')
    if len(reviewer)>120 or len(reason)>2000:
        raise ValueError('Review metadata too long')
    with closing(connect(database)) as db:
        require_base(db)
        if 'company_sec_review_history' not in tables(db):
            raise ValueError('Run --init before review decisions')
        with db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT review_status FROM company_sec_match_review WHERE group_id=? AND cik=?',(group_id,cik)).fetchone()
            if old is None:
                raise ValueError('Candidate pair not found')
            if old[0] != expected_status:
                raise ValueError('Review status changed; reload candidate before updating')
            if old[0] == status:
                raise ValueError('No status change requested')
            db.execute('UPDATE company_sec_match_review SET review_status=? WHERE group_id=? AND cik=?',(status,group_id,cik))
            now=datetime.now(timezone.utc).isoformat()
            db.execute('''INSERT INTO company_sec_review_history
                (group_id,cik,previous_status,new_status,reviewer,reason,reviewed_at)
                VALUES (?,?,?,?,?,?,?)''',(group_id,cik,old[0],status,reviewer.strip(),reason.strip(),now))
    return {'status':'updated','group_id':group_id,'cik':cik,'previous_status':old[0],
            'review_status':status,'reviewed_at':now,
            'note':'Human review decision on candidate linkage, not proof of current facility ownership.'}


def audit(database=DEFAULT_DB):
    with closing(connect(database, True)) as db:
        require_base(db)
        counts=dict(db.execute('SELECT review_status,COUNT(*) FROM company_sec_match_review GROUP BY review_status'))
        invalid={k:v for k,v in counts.items() if k not in STATUSES}
        history=db.execute('SELECT COUNT(*) FROM company_sec_review_history').fetchone()[0] if 'company_sec_review_history' in tables(db) else 0
        missing_history=0
        if 'company_sec_review_history' in tables(db):
            missing_history=db.execute('''SELECT COUNT(*) FROM company_sec_match_review m
                WHERE m.review_status!='pending' AND NOT EXISTS
                (SELECT 1 FROM company_sec_review_history h WHERE h.group_id=m.group_id AND h.cik=m.cik)''').fetchone()[0]
    return {'status':'ok' if not invalid and not missing_history else 'needs_review',
            'total_candidates':sum(counts.values()),'review_statuses':counts,
            'history_rows':history,'invalid_statuses':invalid,'decisions_without_history':missing_history}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database',default=str(DEFAULT_DB))
    actions=p.add_mutually_exclusive_group(required=True)
    for action in ('init','queue','detail','decide','audit'):
        actions.add_argument('--'+action,action='store_true')
    p.add_argument('--group-id');p.add_argument('--cik')
    p.add_argument('--status',default='pending');p.add_argument('--expected-status',default='pending')
    p.add_argument('--reviewer');p.add_argument('--reason')
    p.add_argument('--limit',type=int,default=30);p.add_argument('--offset',type=int,default=0)
    p.add_argument('--output')
    a=p.parse_args()
    if a.init: result=init(a.database)
    elif a.queue: result=queue(a.database,a.status,a.limit,a.offset)
    elif a.audit: result=audit(a.database)
    elif a.detail:
        if not a.group_id or not a.cik: p.error('--detail requires --group-id and --cik')
        result=detail(a.database,a.group_id,a.cik)
    else:
        if not all((a.group_id,a.cik,a.reviewer,a.reason)): p.error('--decide requires --group-id --cik --reviewer --reason')
        result=decide(a.database,a.group_id,a.cik,a.status,a.reviewer,a.reason,a.expected_status)
    payload=json.dumps(result,ensure_ascii=False,indent=2)
    if a.output:
        path=Path(a.output);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(payload+'\n',encoding='utf-8')
    print(payload)

if __name__=='__main__': main()
