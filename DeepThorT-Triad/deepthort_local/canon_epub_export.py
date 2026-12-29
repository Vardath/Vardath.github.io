"""Reviewed exact canon manuscript epub edition."""
from pathlib import Path
import argparse,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import canon_book_export as edition
from deepthort_local.canon_book_export import checked,paths
def review(root,source,output,exclude=()):return edition.review(root,source,output,exclude,suffix='.epub')
def execute(root,plan):return edition.execute(root,plan,suffix='.epub')
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:print(json.dumps({'status':'blocked','error_type':type(e).__name__}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
