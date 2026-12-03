"""Repair source-proven GDP metadata only, with online backup and unchanged values."""
import argparse,json,sqlite3,hashlib
from pathlib import Path
from contextlib import closing
from ingest.bea_units import unit_from_metadata

def repair(root,output,apply=False):
    root=Path(root).resolve();output=Path(output);output.mkdir(parents=True,exist_ok=True)
    database=root/'runtime/kotra.sqlite';changes=[];skipped=[]
    with closing(sqlite3.connect((root/'runtime/raw_imports.sqlite').as_uri()+'?mode=ro',uri=True)) as raw,closing(sqlite3.connect(database.as_uri()+'?mode=ro',uri=True)) as db:
        for table in ('economic_observations','economic_county_observations'):
            for sha,old,n in db.execute("SELECT raw_sha256,unit,COUNT(*) FROM "+table+" WHERE source='bea' GROUP BY raw_sha256,unit"):
                record=raw.execute('SELECT stored_path FROM raw_imports WHERE sha256=?',(sha,)).fetchone()
                if not record:skipped.append([table,sha,'missing provenance']);continue
                p=root/record[0];data=p.read_bytes()
                if hashlib.sha256(data).hexdigest()!=sha:raise ValueError('Raw hash mismatch')
                result=json.loads(data)['BEAAPI']['Results'];units={unit_from_metadata(result,row)for row in result['Data']}
                if len(units)!=1 or 'bea_unit_unconfirmed' in units:skipped.append([table,sha,'unconfirmed unit']);continue
                unit=next(iter(units))
                if unit!=old:changes.append({'table':table,'sha':sha,'before':old,'after':unit,'rows':n})
        if apply and changes:
            backup=output/'core_before_units.sqlite'
            if backup.exists():raise ValueError('Backup exists; use a fresh output directory')
            with closing(sqlite3.connect(backup)) as dest:
                db.backup(dest)
                if dest.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('Backup integrity')
    if apply and changes:
        with closing(sqlite3.connect(database)) as db,db:
            db.execute('BEGIN IMMEDIATE')
            for r in changes:
                db.execute('UPDATE '+r['table']+' SET unit=? WHERE source=? AND raw_sha256=? AND unit=?',(r['after'],'bea',r['sha'],r['before']))
            if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('Post-update integrity')
    report={'apply':apply,'changes':changes,'rows':sum(r['rows']for r in changes),'skipped':skipped,'numeric_values_modified':False}
    (output/'repair.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--output',type=Path,required=True);p.add_argument('--apply',action='store_true');a=p.parse_args();r=repair(a.root,a.output,a.apply);print(json.dumps({'rows':r['rows'],'skipped':len(r['skipped']),'apply':r['apply']}))
