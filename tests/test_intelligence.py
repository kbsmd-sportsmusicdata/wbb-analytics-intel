import sys,json,datetime as dt
from pathlib import Path
import pandas as pd
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
from intelligence import population,table,put,verify_feed,pick_referrals,registry,admitted,from_store,open_release,build,POL,LIMIT,check_ref
from operational_receipt import make_receipt
from readout import readout
from runner import Blocked,time_of,dump,sha
from test_state import fake,init,NOW,A,B,C
from state import promote,rollback,pointer

def players(records):
 return pd.DataFrame([dict(api_season=2026,player_id=p,team_id=t,DISPLAY_NAME=p,TEAM_NAME=t,wx_native_exposure_eligible=e,fingerprint_games=g,fingerprint_minutes=g*20,fingerprint_possessions=g*40) for p,t,e,g in records])
def test_population_all_dispositions():
 a=players([('01','x',False,4),('02','x',True,5),('03','x',True,5),('04','x',False,1),('05','x',True,5)])
 b=players([('01','x',True,5),('02','x',False,4),('03','x',True,6),('04','x',False,2),('05','y',True,5),('06','z',False,1)])
 s,m=population(a,b,2026);assert (s['gained'],s['lost'],s['entered'],s['exited'],s['entered_eligible'],s['exited_eligible'])==(1,1,2,1,1,1);assert set(m.transition)=={'GAINED','LOST','BOTH','NEITHER','ENTERED_OR_CHANGED_TEAM','EXITED_OR_CHANGED_TEAM'}
def test_duplicate_identity():
 a=players([('01','x',False,4),('01','x',True,5)])
 with pytest.raises(pd.errors.MergeError):population(a,a,2026)
def test_page_budget(tmp_path):
 rs=[{'id':i,'name':'é'*900} for i in range(50)];x=table(tmp_path,'test',rs,['id','name']);assert x['rows']==50 and x['pages']>1 and max(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file())<=LIMIT
 def _bad():table(tmp_path,'bad',[{'text':'x'*(LIMIT+1)}],['text'])
 with pytest.raises(Blocked,match='SINGLE_RECORD_TOO_LARGE'):_bad()
def test_registry_guard():
 r=registry();assert len(r)==570;admitted(r,'ESPN_D1_PLAYER:EFG:all:base:native')
 with pytest.raises(Blocked):admitted(r,'unregistered')
 withheld=r[r.measurement_release!='NATIVE_SEASON_SOURCE_ONLY_PROVISIONAL'].index[0]
 with pytest.raises(Blocked):admitted(r,withheld)
def test_small_ref_rejected():
 r=pd.DataFrame([dict(kind='skill',group='Guard',metric='x',valid=True,stored_valid=True,quantiles_match=True,stored_percentile_match=True,exact_n=29,stored_n=29)]).set_index(['kind','group','metric'])
 with pytest.raises(Blocked):check_ref(r,'skill','Guard','x',29)
def test_referral_diversity():
 rs=[]
 for i,k in enumerate(POL['selection_order']):
  for j in range(2):rs.append(dict(signal=k,player_id=str(j if j==0 else i+1),team_id=str(j if j==0 else i+1),team='A' if j==0 else 'B',player=str(i),evidence={'a':i}))
 p=pick_referrals(rs);assert len(p)==5 and len({(x['player_id'],x['team_id']) for x in p})==5;assert p==pick_referrals(list(reversed(rs)))
@pytest.mark.parametrize('stage',['configuration','checkout','runtime','parity','binding','source_checkout','stage','state_checkout','feed','artifact'])
def test_failure_receipts(stage):
 r=make_receipt(phase='validate',job_status='failure',steps={stage:'failure'},metadata={'run_id':'secret with spaces'},feed_status={'status':'STAGED_PROVISIONAL_FEED'});assert r['status']=='BLOCKED' and r['failed_stage']==stage and not r['emit_fresh_referrals'] and r['attempt_run_id'] is None
@pytest.mark.parametrize('phase,kwargs,status',[('upstream',{'upstream_conclusion':'failure'},'BLOCKED'),('validate',{'feed_status':{'status':'NO_CHANGE'}},'NO_CHANGE'),('validate',{'steps':{'parity':'success','feed':'skipped'}},'PARITY_ONLY_PASS'),('validate',{'feed_status':{'status':'STAGED_PROVISIONAL_FEED'}},'STAGED_PROVISIONAL_FEED'),('promote',{'promotion':{'status':'ACCEPTED_PROVISIONAL'}},'BLOCKED'),('promote',{'promotion':{'status':'REMOTE_PROMOTION_UNCONFIRMED','remote_push_status':'FAILED_OR_UNCONFIRMED'}},'REMOTE_PROMOTION_UNCONFIRMED'),('promote',{'promotion':{'status':'ACCEPTED_PROVISIONAL','remote_push_status':'SUCCESS'}},'ACCEPTED_PROVISIONAL')])
def test_attempt_dispositions(phase,kwargs,status):
 assert make_receipt(phase=phase,job_status='success',**kwargs)['status']==status

def test_duplicate_and_rollback(tmp_path):
 s,a=init(tmp_path);r=from_store(a,s,tmp_path/'feed');assert r['status']=='NO_CHANGE' and not (tmp_path/'feed').exists();b=fake(tmp_path/'b',B);promote(s,b,1,False,NOW);rollback(s,A+'__test',2,'test recovery');assert readout(s,last_consumed=B+'__test',now=NOW)['status']=='ROLLED_BACK_NO_FRESH_REFERRALS';assert from_store(b,s,tmp_path/'duplicate')['status']=='NO_CHANGE';assert pointer(s)['source_run_id']==A

def test_no_compact_pointer(tmp_path):
 s,a=init(tmp_path)
 with pytest.raises(FileNotFoundError):readout(s,initialize=True,now=NOW)

def test_fixture_not_production(tmp_path):
 p=fake(tmp_path/'x',A,reader='flat-test')
 with pytest.raises(Blocked,match='NOT_PROMOTABLE'):open_release(p,False)

def test_readout_receipt_chain_and_ack(tmp_path):
 from intelligence import jbytes,csvbytes,SCOPE
 from state import atomic_json
 s,a=init(tmp_path);sp=pointer(s);rid=sp['release_id'];audit=s/'audit'/rid;f=audit/'intelligence';f.mkdir(parents=True)
 cols=['api_season','players','eligible','prior_available','vintage_changed','gained','lost','entered','exited'];seasons=[dict(api_season=2026,players=0,eligible=0,prior_available=False,vintage_changed=None)];tabs={name:table(f,name,[],['player_id']) for name in ['signals','transitions','referrals']}
 su=dict(status='STAGED_PROVISIONAL_FEED',scope=SCOPE,production_authorized=False,combined_denominator_authorized=False,source_release_id=rid,source_receipt_sha256=sp['receipt_sha256'],seasons=seasons,tables=tabs,comparison_status='NO_PRIOR_ACCEPTED_RELEASE',referrals=0);put(f/'summary.json',jbytes(su));put(f/'summary.csv',csvbytes([{k:v.get(k) for k in cols} for v in seasons],cols));pr=dict(status='ACCEPTED_PROVISIONAL',release_id=rid,revision=1,intelligence_summary_sha256=sha(f/'summary.json'));dump(audit/'promotion_receipt.json',pr);cp=dict(status='ACCEPTED_PROVISIONAL',release_id=rid,revision=1,source_run_id=A,release_receipt_sha256=sp['receipt_sha256'],summary_path=f'audit/{rid}/intelligence/summary.json',summary_sha256=sha(f/'summary.json'),promotion_receipt_sha256=sha(audit/'promotion_receipt.json'),scope=SCOPE,production_authorized=False,combined_denominator_authorized=False);atomic_json(s/'state/latest_intelligence.json',cp)
 with pytest.raises(Blocked,match='READOUT_STATE_REQUIRED'):readout(s,now=NOW)
 assert readout(s,initialize=True,now=NOW)['status']=='ACCEPTED_PROVISIONAL';assert not readout(s,initialize=True,now=NOW)['fresh_referrals'];assert readout(s,last_consumed=rid,now=NOW)['status']=='NO_CHANGE'
 with pytest.raises(Blocked,match='STALE_OR_FUTURE_SOURCE'):readout(s,last_consumed='other',now=NOW+dt.timedelta(hours=10))
 (f/'summary.json').write_bytes((f/'summary.json').read_bytes()+b' ')
 with pytest.raises(Blocked,match='SUMMARY_HASH_MISMATCH'):readout(s,last_consumed='other',now=NOW)

def test_feed_failure_does_not_publish(tmp_path):
 a=fake(tmp_path/'a',A,reader='flat-test');target=tmp_path/'feed'
 with pytest.raises(Blocked):build(a,target)
 assert not target.exists()

def test_corrupt_state_duplicate_rejected(tmp_path):
 s,a=init(tmp_path);b=fake(tmp_path/'b',A,'different')
 with pytest.raises(Blocked,match='SAME_RUN_CONFLICT'):from_store(b,s,tmp_path/'feed')
 assert pointer(s)['revision']==1 and not (tmp_path/'feed').exists()
