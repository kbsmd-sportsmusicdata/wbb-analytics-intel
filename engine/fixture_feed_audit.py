"""Reproduce the known paired and baseline-only intelligence feeds from parity fixtures.
Independent vectorized event reconciliation; never a production acceptance receipt.
"""
import argparse,json,shutil,tempfile
from pathlib import Path
import pandas as pd,numpy as np
from runner import req,dump,sha,fingerprint,KEY
from intelligence import build,verify_feed,POL,LIMIT
A='20261126T085846Z';B='20261128T003152Z'
def read_table(root,name):
 d=root/name;idx=json.loads((d/'index.json').read_text());out=[]
 for i in idx['page_indexes']:
  for page in json.loads((d/i['path']).read_text()):out.extend(json.loads((d/page['json']['path']).read_text()))
 return out
def audit(parity,out):
 parity,out=Path(parity),Path(out);out.mkdir(parents=True,exist_ok=False);r=json.loads((parity/'parity_receipt.json').read_text());req(r['files_passed']==12 and r['engine_sha256']==fingerprint(),'FIXTURE_PARITY_ENGINE_MISMATCH');a=parity/A;b=parity/B
 base=build(a,out/'baseline_only',fixture=True);pair=build(b,out/'paired_feed',a,fixture=True);checks=[]
 def ck(n,v):req(v,n);checks.append({'check':n,'status':'PASS'})
 ck('baseline only: no false transitions or referrals',base['comparison_status']=='NO_PRIOR_ACCEPTED_RELEASE' and not base['referrals'] and base['tables']['transitions']['rows']==0 and base['tables']['signals']['rows']==0)
 ck('paired current counts',[(x['players'],x['eligible']) for x in pair['seasons']]==[(4677,3142),(4570,2185)])
 ck('historical vintage unchanged',pair['seasons'][0]['vintage_changed'] is False and pair['seasons'][0]['gained']==0)
 ck('current transitions',all(pair['seasons'][1][k]==v for k,v in {'matched':4560,'both_eligible':2074,'gained':111,'lost':0,'entered':10,'exited':0,'entered_eligible':0}.items()))
 p,q=[pd.read_csv(x/'season=2026/enhanced_players.csv',dtype={'player_id':str,'team_id':str},low_memory=False) for x in (a,b)];x=p.merge(q,on=KEY,how='inner',suffixes=('_old','_new'),validate='one_to_one');c=x.wx_native_exposure_eligible_new.eq(True)
 for col in ['feature_version','derived_rate_model','peer_output_population','position_group']:c &= x[col+'_old'].notna()&x[col+'_old'].eq(x[col+'_new'])
 c &= x.fingerprint_games_new.gt(x.fingerprint_games_old)&x.fingerprint_possessions_new.gt(x.fingerprint_possessions_old)&x.fingerprint_minutes_new.ge(x.fingerprint_minutes_old);z=x[c];eligible=z[z.wx_native_exposure_eligible_old.eq(True)];gains=z[~z.wx_native_exposure_eligible_old.eq(True)]
 tt,uu=[pd.read_csv(v/'season=2026/film_review_topics.csv',dtype={'player_id':str,'team_id':str}) for v in (a,b)];sk=KEY+['skill','component'];newtopic=uu.merge(tt[sk],on=sk,how='left',indicator=True);newtopic=newtopic[newtopic._merge.eq('left_only')];expected=set()
 for kind,sub in [('NEWLY_ELIGIBLE_MODELED_TOPIC',uu.merge(gains[KEY],on=KEY)),('NEW_QUALIFYING_MODELED_TOPIC',newtopic.merge(eligible[KEY],on=KEY))]:
  expected.update((v.player_id,v.team_id,kind,v.skill,v.component) for v in sub.itertuples(index=False))
 # independently constrain display movements to valid recomputed position reference groups and finite native bounds.
 refs=[]
 for v in (a,b):
  rr=pd.read_csv(v/'season=2026/reference_verification.csv');rr=rr[(rr.kind=='position')&rr.valid&rr.stored_valid&rr.quantiles_match.eq(True)&rr.stored_percentile_match.eq(True)&rr.exact_n.ge(30)&rr.exact_n.eq(rr.stored_n)];refs.append(set(zip(rr.group,rr.metric)))
 groups={g for g in eligible.position_group_new.unique() if all((g,k) in r for r in refs for k in ('usage','efg','tov'))};v=eligible[eligible.position_group_new.isin(groups)].copy();valid=pd.Series(True,index=v.index)
 for k,lo,hi in [('EFG',0,150),('usage_pct',0,100),('turnover_pct_display',0,100)]:valid &= v[k+'_old'].between(lo,hi)&v[k+'_new'].between(lo,hi)
 v=v[valid];e=v.EFG_new-v.EFG_old;u=v.usage_pct_new-v.usage_pct_old;t=v.turnover_pct_display_new-v.turnover_pct_display_old
 for kind,mask in [('EFFICIENCY_AND_DISCIPLINE',e.ge(POL['min_efg_change_pp'])&t.le(POL['max_stable_turnover_change_pp'])),('RESPONSIBILITY_WITH_STABLE_COST',u.ge(POL['min_usage_change_pp'])&e.ge(0)&t.le(POL['max_stable_turnover_change_pp'])),('RESPONSIBILITY_COST_REVIEW',u.ge(POL['min_usage_change_pp'])&t.ge(POL['min_turnover_increase_pp']))]:expected.update((w.player_id,w.team_id,kind,None,None) for w in v[mask].itertuples(index=False))
 sig=read_table(out/'paired_feed','signals');actual={(w['player_id'],w['team_id'],w['signal'],w['evidence'].get('skill'),w['evidence'].get('component')) for w in sig};ck('independent exact event-key parity',len(sig)==len(actual)==len(expected) and actual==expected);ck('expected frozen signal counts',pair['signal_counts']=={'NEWLY_ELIGIBLE_MODELED_TOPIC':222,'NEW_QUALIFYING_MODELED_TOPIC':169,'EFFICIENCY_AND_DISCIPLINE':21,'RESPONSIBILITY_WITH_STABLE_COST':1,'RESPONSIBILITY_COST_REVIEW':2})
 ck('source receipt linkage',all(w['current_receipt_sha256']==sha(b/'receipt.json') and w['prior_receipt_sha256']==sha(a/'receipt.json') for w in sig));ck('all evidence scopes',all(w['scope']=='NATIVE_PROVISIONAL_ONLY' and not w['confirmed_capability'] and not w['production_authorized'] and not w['combined_denominator_authorized'] for w in sig));
 rf=read_table(out/'paired_feed','referrals');ck('five distinct referrals subset of events',len(rf)==5 and len({(w['player_id'],w['team_id']) for w in rf})==5 and all(w in sig for w in rf));tr=read_table(out/'paired_feed','transitions');ck('121 transition rows unique',len(tr)==121 and len({(w['api_season'],w['player_id'],w['team_id']) for w in tr})==121)
 integrity={name:verify_feed(out/name) for name in ('baseline_only','paired_feed')};ck('all pages byte budget',all(x['max_bytes']<=LIMIT for x in integrity.values()));
 with tempfile.TemporaryDirectory() as td:
  dest=Path(td)/'corrupt';shutil.copytree(out/'paired_feed',dest);f=dest/'signals/0001.json';f.write_bytes(f.read_bytes()+b' ')
  try:verify_feed(dest);ok=False
  except Exception:ok=True
  ck('corrupt signal page rejected',ok)
 result={'status':'FROZEN_FEED_AUDIT_PASS','reader':r['reader'],'source_runs':[A,B],'engine_sha256':fingerprint(),'checks':checks,'integrity':integrity,'signals':len(sig),'distinct_signal_player_team_keys':pair['signal_player_count'],'referrals':len(rf),'test_only':True};dump(out/'feed_audit_receipt.json',result);return result
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--parity',required=True);p.add_argument('--out',required=True);a=p.parse_args();print(json.dumps(audit(a.parity,a.out),indent=2))
