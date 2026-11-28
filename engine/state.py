"""Local atomic state store. In CI the entire transaction is committed to a dedicated
Git repository and published with a normal fast-forward push (remote CAS).
Staged receipt remains immutable; accepted status lives in pointer/history.
"""
import argparse, contextlib, datetime as dt, fcntl, json, os, re, shutil, tempfile, uuid
from pathlib import Path
from runner import req, sha, load, dump, time_of, check_fresh
HEX=re.compile(r'[0-9a-f]{64}'); RID=re.compile(r'[A-Za-z0-9_-]{1,150}')
STATE='state/latest_accepted.json'
def syncdir(p):
 fd=os.open(p,os.O_RDONLY);os.fsync(fd);os.close(fd)
def atomic_json(p,obj):
 p.parent.mkdir(parents=True,exist_ok=True);fd,n=tempfile.mkstemp(prefix='.pending-',dir=p.parent)
 try:
  with os.fdopen(fd,'w') as f:json.dump(obj,f,sort_keys=True,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
  os.replace(n,p);syncdir(p.parent)
 finally:
  if os.path.exists(n):os.unlink(n)
@contextlib.contextmanager
def lock(store):
 store.mkdir(parents=True,exist_ok=True);p=store/('.git/wbb.lock' if (store/'.git').is_dir() else '.wbb.lock')
 with p.open('a') as f:
  fcntl.flock(f,fcntl.LOCK_EX);yield

def verify_release(path,expected=None):
 path=Path(path);req(path.is_dir() and not path.is_symlink(),'MISSING_RELEASE');receipt=path/'receipt.json';req(receipt.is_file() and not receipt.is_symlink(),'MISSING_RECEIPT');h=sha(receipt);req(expected is None or h==expected,'RECEIPT_HASH_MISMATCH');r=load(receipt);req(RID.fullmatch(r['release_id']),'INVALID_RELEASE_ID');time_of(r['source_run_id']);req(r['status']=='STAGED_PROVISIONAL' and r['reader']=='pyarrow' and r['scope']=='NATIVE_PROVISIONAL_ONLY','NOT_PROMOTABLE');req(r['production_authorized'] is False and r['combined_denominator_authorized'] is False,'SCOPE_VIOLATION');req(set(r['source_input_sha256'])=={f'season={y}/{f}.parquet' for y in (2025,2026) for f in ('player_peer_features','player_skill_peer_features','peer_benchmark_reference')},'INCOMPLETE_INPUTS');req(all(HEX.fullmatch(v) for v in r['source_input_sha256'].values()),'INVALID_INPUT_HASH');expected_files={'source_manifest.json'}|{f'season={y}/{f}.csv' for y in (2025,2026) for f in ('enhanced_players','film_review_topics','reference_verification')};req(set(r['output_sha256'])==expected_files,'OUTPUT_CONTRACT');req(not any(p.is_symlink() for p in path.rglob('*')),'SYMLINK_IN_RELEASE');actual={str(p.relative_to(path)) for p in path.rglob('*') if p.is_file()};req(actual==expected_files|{'receipt.json'},'UNEXPECTED_RELEASE_FILES');
 for name,v in r['output_sha256'].items():req(HEX.fullmatch(v) and sha(path/name)==v,'OUTPUT_HASH_MISMATCH '+name)
 req(sha(path/'source_manifest.json')==r['source_manifest_sha256'],'SOURCE_MANIFEST_HASH_MISMATCH');m=load(path/'source_manifest.json');req(m['source_run_id']==r['source_run_id'] and all(m['output_sha256'][k]==v for k,v in r['source_input_sha256'].items()),'SOURCE_RECEIPT_MISMATCH');req(r['publication_binding']['source_run_id']==r['source_run_id'] and r['publication_binding']['publication_sha']==r['source_commit'] and r['publication_binding']['manifest_sha256']==r['source_manifest_sha256'] and r['publication_binding']['upstream_conclusion']=='success','BINDING_MISMATCH');return r,h

def pointer(store):
 p=store/STATE
 if not p.exists():return None
 s=load(p);req(s['state_schema_version']==1 and s['status']=='ACCEPTED_PROVISIONAL' and s['revision']==len(s['history']),'INVALID_STATE');req(RID.fullmatch(s['release_id']),'INVALID_POINTER_RELEASE_ID');req(s['history'][-1]['release_id']==s['release_id'] and s['history'][-1]['receipt_sha256']==s['receipt_sha256'],'HISTORY_POINTER_MISMATCH');
 r,h=verify_release(store/'releases'/s['release_id'],s['receipt_sha256']);req(s['source_run_id']==r['source_run_id'] and s['context_sha256']==r['context_sha256'],'POINTER_SOURCE_MISMATCH');req(s['high_water_run_id']==max(e['source_run_id'] for e in s['history']),'HIGH_WATER_MISMATCH');return s

def compare_and_swap(store,expected_revision):
 s=pointer(store);req((s['revision'] if s else 0)==expected_revision,'POINTER_CAS_CONFLICT');return s

def same_source(r,old):return all(r[k]==old[k] for k in ('source_input_sha256','source_manifest_sha256','context_sha256','engine_sha256','source_commit','output_sha256'))
def promote(store,stage,expected_revision,initialize=False,now=None):
 store=Path(store).resolve();stage=Path(stage).resolve();req(not stage.is_relative_to(store),'STAGE_MUST_BE_OUTSIDE_STORE');r,h=verify_release(stage);now=now or dt.datetime.now(dt.timezone.utc)
 with lock(store):
  s=compare_and_swap(store,expected_revision);req(s is not None or initialize,'INITIALIZATION_REQUIRED');req(not(s and initialize),'ALREADY_INITIALIZED');check_fresh(r['source_run_id'],now)
  if s:
   req(s['context_sha256']==r['context_sha256'],'CONTEXT_CHANGE_REQUIRES_REVIEW');req(time_of(r['source_run_id'])>=time_of(s['high_water_run_id']),'SOURCE_REGRESSION');
   if r['source_run_id']==s['high_water_run_id']:
    matches=[e for e in s['history'] if e['source_run_id']==r['source_run_id']];old=verify_release(store/'releases'/matches[-1]['release_id'],matches[-1]['receipt_sha256'])[0];req(same_source(r,old),'SAME_RUN_CONFLICT');return {'status':'NO_CHANGE','revision':s['revision'],'release_id':s['release_id'],'rolled_back':s['source_run_id']!=s['high_water_run_id']}
  dst=store/'releases'/r['release_id'];dst.parent.mkdir(parents=True,exist_ok=True)
  if dst.exists():
   old,oh=verify_release(dst);req(oh==h,'IMMUTABLE_RELEASE_COLLISION')
  else:
   temp=Path(tempfile.mkdtemp(prefix='.release-',dir=dst.parent))
   try:
    shutil.copytree(stage,temp,dirs_exist_ok=True);verify_release(temp,h)
    for file in temp.rglob('*'):
     if file.is_file():
      with file.open('rb') as f:os.fsync(f.fileno())
    for folder in sorted((p for p in temp.rglob('*') if p.is_dir()),key=lambda p:len(p.parts),reverse=True):syncdir(folder)
    syncdir(temp);os.rename(temp,dst);syncdir(dst.parent)
   finally:
    if temp.exists():shutil.rmtree(temp)
  # Receipt and immutable files exist before pointer can advance. History in same atomic JSON transaction.
  event=dict(action='PROMOTE',source_run_id=r['source_run_id'],release_id=r['release_id'],receipt_sha256=h,timestamp=now.isoformat(),prior_release_id=s['release_id'] if s else None)
  nxt=dict(state_schema_version=1,status='ACCEPTED_PROVISIONAL',revision=expected_revision+1,source_run_id=r['source_run_id'],high_water_run_id=r['source_run_id'],release_id=r['release_id'],receipt_sha256=h,context_sha256=r['context_sha256'],history=(s['history'] if s else [])+[event]);atomic_json(store/STATE,nxt);return {'status':'ACCEPTED_PROVISIONAL','revision':nxt['revision'],'release_id':nxt['release_id']}
def rollback(store,target,expected_revision,reason):
 store=Path(store).resolve();req(reason.strip(),'ROLLBACK_REASON_REQUIRED');req(RID.fullmatch(target),'INVALID_RELEASE_ID')
 with lock(store):
  s=compare_and_swap(store,expected_revision);req(s and target!=s['release_id'],'INVALID_ROLLBACK_TARGET');matches=[e for e in s['history'] if e['release_id']==target and e['action']=='PROMOTE'];req(matches,'TARGET_NOT_PREVIOUSLY_ACCEPTED');e=matches[-1];r,h=verify_release(store/'releases'/target,e['receipt_sha256']);req(r['context_sha256']==s['context_sha256'],'ROLLBACK_CONTEXT_MISMATCH');s['history'].append(dict(action='ROLLBACK',source_run_id=r['source_run_id'],release_id=target,receipt_sha256=h,prior_release_id=s['release_id'],timestamp=dt.datetime.now(dt.timezone.utc).isoformat(),reason=reason));s.update(revision=expected_revision+1,source_run_id=r['source_run_id'],release_id=target,receipt_sha256=h);atomic_json(store/STATE,s);atomic_json(store/'state/latest_intelligence.json',dict(status='ROLLED_BACK_NO_FRESH_REFERRALS',release_id=target,revision=s['revision'],source_run_id=s['source_run_id'],high_water_run_id=s['high_water_run_id'],release_receipt_sha256=h,scope='NATIVE_PROVISIONAL_ONLY',production_authorized=False,combined_denominator_authorized=False));return s
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--store',required=True);p.add_argument('--expected-revision',type=int,required=True);g=p.add_mutually_exclusive_group(required=True);g.add_argument('--stage');g.add_argument('--rollback');p.add_argument('--initialize',action='store_true');p.add_argument('--reason',default='');a=p.parse_args();print(json.dumps(promote(a.store,a.stage,a.expected_revision,a.initialize) if a.stage else rollback(a.store,a.rollback,a.expected_revision,a.reason),indent=2))
