"""Sanitized operational attempt receipts; never claim remote success from local state."""
import argparse,json,os,re
from pathlib import Path
from datetime import datetime,timezone
STAGES=['configuration','checkout','runtime','parity','binding','source_checkout','stage','state_checkout','feed','artifact','promotion','remote_push','upstream']
def safe_id(s):return str(s) if re.fullmatch(r'[A-Za-z0-9_-]{1,150}',str(s or '')) else None
def make_receipt(*,phase,job_status,steps=None,metadata=None,feed_status=None,promotion=None,upstream_conclusion=None):
 steps=steps or {};metadata=metadata or {};feed_status=feed_status or {};promotion=promotion or {};stage=next((k for k in STAGES if steps.get(k) in ('failure','cancelled')),'unknown');status='BLOCKED';reason='OPERATION_NOT_CONFIRMED';pointer='NOT_TOUCHED_BY_THIS_ATTEMPT'
 if phase=='upstream':reason='UPSTREAM_NOT_SUCCESSFUL';stage='upstream'
 elif phase=='validate':
  if job_status=='success':
   if feed_status.get('status')=='NO_CHANGE':status='NO_CHANGE';reason='DUPLICATE_ACCEPTED_SOURCE'
   elif feed_status.get('status')=='STAGED_PROVISIONAL_FEED':status='STAGED_PROVISIONAL_FEED';reason='VALIDATION_ONLY'
   elif steps.get('parity')=='success' and steps.get('feed')=='skipped':status='PARITY_ONLY_PASS';reason='NO_PUBLICATION_REQUESTED'
   else:reason='MISSING_VALIDATION_RECEIPT'
  else:reason='VALIDATION_STAGE_FAILED'
 elif phase=='promote':
  pointer='VERIFY_REMOTE_BEFORE_RETRY'
  if promotion.get('status')=='NO_CHANGE' and job_status=='success':status='NO_CHANGE';reason='DUPLICATE_ACCEPTED_SOURCE';pointer='NO_PUSH_PERFORMED'
  elif promotion.get('remote_push_status')=='SUCCESS' and promotion.get('status')=='ACCEPTED_PROVISIONAL':status='ACCEPTED_PROVISIONAL';reason='REMOTE_PUSH_REPORTED_SUCCESS';pointer='PUSH_CONFIRMED_BY_GIT'
  elif promotion.get('remote_push_status')=='FAILED_OR_UNCONFIRMED' or promotion.get('status')=='REMOTE_PROMOTION_UNCONFIRMED':status='REMOTE_PROMOTION_UNCONFIRMED';reason='REMOTE_PUSH_FAILED_OR_UNCONFIRMED';stage='remote_push'
  else:reason='PROMOTION_NOT_CONFIRMED'
 return dict(receipt_version='WBB_OPS_0.3.1',status=status,phase=phase,reason_code=reason,failed_stage=stage if status in ('BLOCKED','REMOTE_PROMOTION_UNCONFIRMED') else None,job_status=job_status if job_status in ('success','failure','cancelled','skipped') else 'unknown',upstream_conclusion=upstream_conclusion if upstream_conclusion in ('success','failure','cancelled','timed_out','skipped','action_required','neutral','stale','startup_failure') else None,attempt_run_id=safe_id(metadata.get('run_id')),attempt_number=safe_id(metadata.get('attempt')),upstream_run_id=safe_id(metadata.get('upstream_run_id')),source_run_id=safe_id(feed_status.get('source_run_id') or metadata.get('source_run_id')),timestamp_utc=datetime.now(timezone.utc).isoformat(),pointer_disposition=pointer,emit_fresh_referrals=False,production_authorized=False,combined_denominator_authorized=False,recovery='Verify accepted remote pointer and immutable receipt; review failure and rerun a fresh pinned publication with explicit authorization. Never force push or fabricate success.' if status in ('BLOCKED','REMOTE_PROMOTION_UNCONFIRMED') else 'Consume referrals only after verifying accepted pointer and summary hash; NO_CHANGE emits none.')
def read_json(path):
 try:return json.loads(Path(path).read_text())
 except (OSError,ValueError):return {}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--phase',choices=['validate','promote','upstream'],required=True);p.add_argument('--out',required=True);a=p.parse_args();env=os.environ;steps={k:env.get('STEP_'+k.upper(),'unknown') for k in STAGES};r=make_receipt(phase=a.phase,job_status=env.get('JOB_STATUS','unknown'),steps=steps,metadata={'run_id':env.get('GITHUB_RUN_ID'),'attempt':env.get('GITHUB_RUN_ATTEMPT'),'upstream_run_id':env.get('UPSTREAM_RUN_ID'),'source_run_id':env.get('SOURCE_RUN_ID')},feed_status=read_json('candidate/intelligence_status.json'),promotion=read_json('promotion.json'),upstream_conclusion=env.get('UPSTREAM_CONCLUSION'));out=Path(a.out);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(r,indent=2,allow_nan=False)+'\n')
