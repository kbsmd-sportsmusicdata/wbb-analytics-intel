"""Read an accepted feed from one pinned local state checkout; never advances state."""
import argparse,json,datetime as dt
from pathlib import Path
from runner import req,load,sha,check_fresh,Blocked
from state import pointer
from intelligence import verify_feed,SCOPE

def readout(store,last_consumed=None,initialize=False,now=None):
 store=Path(store);s=pointer(store);req(s,'NO_ACCEPTED_STATE');p=load(store/'state/latest_intelligence.json');req(p['release_id']==s['release_id'] and p['revision']==s['revision'] and p['source_run_id']==s['source_run_id'] and p['release_receipt_sha256']==s['receipt_sha256'],'COMPACT_POINTER_MISMATCH');req(p['production_authorized'] is False and p['combined_denominator_authorized'] is False and p['scope']==SCOPE,'POINTER_SCOPE');base={'source_run_id':s['source_run_id'],'release_id':s['release_id'],'revision':s['revision'],'fresh_referrals':False}
 if p['status']=='ROLLED_BACK_NO_FRESH_REFERRALS':return dict(base,status=p['status'],reason='Explicit rollback; do not emit earlier signals')
 req(p['status']=='ACCEPTED_PROVISIONAL','COMPACT_POINTER_NOT_ACCEPTED');req(last_consumed is not None or initialize,'READOUT_STATE_REQUIRED');req(not (last_consumed is not None and initialize),'READOUT_ALREADY_INITIALIZED')
 if last_consumed==p['release_id']:return dict(base,status='NO_CHANGE')
 check_fresh(p['source_run_id'],now or dt.datetime.now(dt.timezone.utc));rid=p['release_id'];audit=store/'audit'/rid;req(p['summary_path']==f'audit/{rid}/intelligence/summary.json','SUMMARY_PATH_MISMATCH');pr=audit/'promotion_receipt.json';req(sha(pr)==p['promotion_receipt_sha256'],'PROMOTION_RECEIPT_HASH_MISMATCH');r=load(pr);req(r['status']=='ACCEPTED_PROVISIONAL' and r['release_id']==rid and r['revision']==s['revision'] and r['intelligence_summary_sha256']==p['summary_sha256'],'PROMOTION_RECEIPT_MISMATCH');f=audit/'intelligence';req(sha(f/'summary.json')==p['summary_sha256'],'SUMMARY_HASH_MISMATCH');verify_feed(f);su=load(f/'summary.json');req(su['status']=='STAGED_PROVISIONAL_FEED' and su['source_release_id']==rid and su['source_receipt_sha256']==p['release_receipt_sha256'],'FEED_RECEIPT_MISMATCH');return dict(base,status='ACCEPTED_PROVISIONAL',fresh_referrals=su['comparison_status']=='DESCRIPTIVE_CUMULATIVE' and su['referrals']>0,summary=su,referral_index=f'audit/{rid}/intelligence/referrals/index.json',acknowledge_after_success=rid)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--store',required=True);p.add_argument('--last-consumed');p.add_argument('--initialize',action='store_true');a=p.parse_args()
 try:print(json.dumps(readout(a.store,a.last_consumed,a.initialize),indent=2))
 except Exception as e:print(json.dumps({'status':'BLOCKED','reason':'READOUT_VALIDATION_FAILED','detail':type(e).__name__,'fresh_referrals':False},indent=2));raise SystemExit(2)
