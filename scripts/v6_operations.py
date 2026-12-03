"""Explicit, non-destructive local operations. No public network binding."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from api.operations import backup,make_access_file


def main():
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='command',required=True)
    for name in('backup','restore-copy'):
        task=sub.add_parser(name);task.add_argument('source');task.add_argument('destination')
    task=sub.add_parser('create-access');task.add_argument('--policy',default='runtime/access_policy.json');task.add_argument('--credentials',default='runtime/private_access_tokens.json')
    args=parser.parse_args()
    if args.command=='create-access':result=make_access_file(args.policy,args.credentials)
    else:result=backup(args.source,args.destination)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
