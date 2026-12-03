"""Hourly event collection runner with exclusive lock, backup and failure journal.

One invocation is suitable for a Windows Task Scheduler action; --watch keeps a
local foreground runner alive. Nothing is scheduled merely by importing it.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from api.operations import backup
from ingest.events_v6 import collect


def run(root,force=False,interval=3600,collector=collect):
    root=Path(root);folder=root/'runtime/v6_operations';folder.mkdir(parents=True,exist_ok=True)
    import msvcrt
    with (folder/'events.lock').open('a+b')as lock:
        if lock.tell()==0:lock.write(b'0');lock.flush()
        lock.seek(0)
        try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:return {'status':'already_running'}
        try:
            marker=folder/'events_status.json'
            old=json.loads(marker.read_text(encoding='utf8'))if marker.is_file()else{}
            if not force and time.time()-old.get('attempt_epoch',0)<interval:return {'status':'not_due'}
            epoch=time.time();stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            database=root/'runtime/events_v6.sqlite'
            if database.is_file():backup(database,folder/'backups'/('events_'+stamp+'.sqlite'))
            results=collector(database,root/'runtime/events_v6_raw')
            result={'attempt_epoch':epoch,'status':'failed'if any(v['status']=='failed'for v in results.values())else'success','sources':results}
            temporary=folder/'events_status.tmp';temporary.write_text(json.dumps(result,indent=2),encoding='utf8');temporary.replace(marker)
            with (folder/'collection_history.jsonl').open('a',encoding='utf8')as log:log.write(json.dumps(result)+'\n')
            return result
        finally:lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--watch',action='store_true');parser.add_argument('--force',action='store_true');parser.add_argument('--interval',type=int,default=3600);args=parser.parse_args()
    if args.interval<300:parser.error('interval must be at least 300 seconds')
    root=Path(__file__).resolve().parents[1]
    try:
        while True:
            result=run(root,args.force,args.interval);print(json.dumps(result),flush=True)
            if not args.watch:raise SystemExit(result['status']=='failed')
            args.force=False;time.sleep(60)
    except KeyboardInterrupt:pass
