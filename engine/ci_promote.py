"""Prepare one transaction in an isolated state checkout. Caller pushes normally;
no force push and no automatic retry. Comparison and pointer land in one git commit.
Never run on a shared working tree. No remote writes in this script.
"""
import argparse,json,subprocess,datetime as dt
from pathlib import Path
from runner import req,load,dump,sha,fingerprint,context,git
from state import pointer,promote,verify_release,atomic_json
from compare import compare
from intelligence import build,verify_feed

def prepare(store,stage,parity,initialize,feed_parity=None):
 store,stage,parity=map(lambda x:Path(x).resolve(),(store,stage,parity));req((store/'.git').is_dir() and not git(store,'status','--porcelain'),'STATE_CHECKOUT_NOT_CLEAN');req(git(store,'branch','--show-current')=='analytics-state','WRONG_STATE_BRANCH')
 gate=load(parity);req(gate['status']=='PYARROW_PARITY_PASS' and gate['files_passed']==12 and len(gate['file_checks'])==12 and all(x['semantic_match'] for x in gate['file_checks']),'PYARROW_PARITY_NOT_ACCEPTED');req(gate['engine_sha256']==fingerprint(),'PARITY_ENGINE_MISMATCH');req(feed_parity is not None,'FEED_PARITY_REQUIRED');fg=load(feed_parity);req(fg['status']=='FROZEN_FEED_AUDIT_PASS' and fg['reader']=='pyarrow' and fg['engine_sha256']==fingerprint() and len(fg['checks'])>=11 and all(x['status']=='PASS' for x in fg['checks']),'FEED_PARITY_NOT_ACCEPTED');r,h=verify_release(stage);req(r['engine_sha256']==fingerprint() and r['context_sha256']==context(),'STAGE_ENGINE_CONTEXT_MISMATCH')
 prior=pointer(store);revision=prior['revision'] if prior else 0;head=git(store,'rev-parse','HEAD');result=promote(store,stage,revision,initialize);result['expected_remote_head']=head
 if result['status']=='NO_CHANGE':return result
 # This is an ephemeral checkout. Any exception before push leaves remote unchanged.
 release=store/'releases'/result['release_id'];audit=store/'audit'/result['release_id'];audit.mkdir(parents=True,exist_ok=False);(audit/'parity_receipt.json').write_bytes(parity.read_bytes());(audit/'feed_audit_receipt.json').write_bytes(Path(feed_parity).read_bytes())
 if prior:
  previous=store/'releases'/prior['release_id'];c=compare(previous,release,audit/'comparison');result['comparison_receipt_sha256']=sha(audit/'comparison/comparison_receipt.json');result['comparison_status']=c['status']
 else:result['comparison_status']='NO_PRIOR_REMOTE_ACCEPTED_RELEASE'
 # Sidecar and pointer are committed together; immutable native receipt remains unchanged.
 feed=audit/'intelligence';build(release,feed,store/'releases'/prior['release_id'] if prior else None);result['intelligence_summary_sha256']=sha(feed/'summary.json');result['intelligence_verification']=verify_feed(feed)
 result['parity_receipt_sha256']=sha(audit/'parity_receipt.json');result['feed_parity_receipt_sha256']=sha(audit/'feed_audit_receipt.json');result['scope']='NATIVE_PROVISIONAL_ONLY';dump(audit/'promotion_receipt.json',result);atomic_json(store/'state/latest_intelligence.json',dict(status='ACCEPTED_PROVISIONAL',release_id=result['release_id'],revision=result['revision'],source_run_id=r['source_run_id'],release_receipt_sha256=h,summary_path=f"audit/{result['release_id']}/intelligence/summary.json",summary_sha256=result['intelligence_summary_sha256'],promotion_receipt_sha256=sha(audit/'promotion_receipt.json'),scope='NATIVE_PROVISIONAL_ONLY',production_authorized=False,combined_denominator_authorized=False));return result
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--store',required=True);p.add_argument('--stage',required=True);p.add_argument('--parity',required=True);p.add_argument('--feed-parity',required=True);p.add_argument('--initialize',action='store_true');p.add_argument('--out',required=True);a=p.parse_args();dump(Path(a.out),prepare(a.store,a.stage,a.parity,a.initialize,a.feed_parity))
