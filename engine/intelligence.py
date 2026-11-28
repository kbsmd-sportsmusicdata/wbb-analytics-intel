"""Compact, hash-bound intelligence feeds; no production or combined-denominator release.
All input evidence is admitted by the existing native release gate. Preview uses
only explicitly verified TEST_ONLY_PASS fixture receipts. No state writes here.
"""
import argparse,csv,datetime as dt,io,json,math,os,shutil,tempfile
from pathlib import Path
import pandas as pd
import numpy as np
from runner import ROOT,req,sha,load,dump,KEY,context,check_fresh,time_of,fingerprint
from state import pointer,verify_release,same_source
from compare import compare
POL=load(ROOT/'config/intelligence_policy.json'); RULES=load(ROOT/'references/peer_benchmark_rules_v2.json'); LIMIT=POL['max_file_bytes']
REPO='https://github.com/kbsmd-sportsmusicdata/wcbb-espn-analytics-pipeline'
SCOPE='NATIVE_PROVISIONAL_ONLY'; WARNING='Descriptive cumulative source snapshots; unknown provider model version and exact game set. No matched-window growth or skill confirmation.'
FIELDS=['api_season','player_id','team_id']
REG=ROOT/'references/metric_eligibility_registry.csv'

def jsonify(v):
 if v is None or pd.isna(v):return None
 if isinstance(v,(np.integer,)):return int(v)
 if isinstance(v,(np.floating,float)):return float(v) if math.isfinite(v) else None
 if isinstance(v,(np.bool_,)):return bool(v)
 return v

def rows(df):return [{k:jsonify(v) for k,v in r.items()} for r in df.to_dict('records')]
def jbytes(x):return (json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode()
def csvbytes(rs,fields):
 s=io.StringIO(newline='');w=csv.DictWriter(s,fieldnames=fields,lineterminator='\n');w.writeheader()
 for r in rs:w.writerow({k:(json.dumps(v,ensure_ascii=False,separators=(',',':')) if isinstance(v,(list,dict)) else v) for k,v in r.items()})
 return s.getvalue().encode()
def put(path,b):
 req(len(b)<=LIMIT,'CONNECTOR_SIZE_LIMIT '+path.name);path.write_bytes(b)
 return {'path':path.name,'bytes':len(b),'sha256':sha(path)}
def table(out,name,rs,fields):
 """Both formats contain the same records. Manifest pages avoid a growing root index."""
 d=out/name;d.mkdir();pages=[];batch=[]
 def emit(batch):
  i=len(pages)+1; a=put(d/f'{i:04d}.json',jbytes(batch));b=put(d/f'{i:04d}.csv',csvbytes(batch,fields));pages.append(dict(rows=len(batch),json=a,csv=b))
 for r in rs:
  candidate=batch+[r]
  if max(len(jbytes(candidate)),len(csvbytes(candidate,fields)))>LIMIT:
   req(batch,'SINGLE_RECORD_TOO_LARGE');emit(batch);batch=[r]
  else:batch=candidate
 if batch or not pages:emit(batch)
 # Per-table manifest shards of 32 entries; root is bounded independently.
 indexes=[]
 for start in range(0,len(pages),32):indexes.append(put(d/f'pages-{start//32+1:03d}.json',jbytes(pages[start:start+32])))
 ix={'rows':len(rs),'pages':len(pages),'page_indexes':indexes,'fields':fields};return put(d/'index.json',jbytes(ix))|{'rows':len(rs),'pages':len(pages),'path':name+'/index.json'}

def registry():
 r=pd.read_csv(REG,low_memory=False);req(len(r)==570 and r.metric_id.is_unique,'MART04_REGISTRY_DRIFT');req(r.production_authorized.eq(False).all() and r.combined_denominator_authorized.eq(False).all(),'MART04_SCOPE_DRIFT');return r.set_index('metric_id')
def admitted(reg,id):
 req(id in reg.index,'UNREGISTERED_METRIC '+id);r=reg.loc[id];req(r.measurement_release=='NATIVE_SEASON_SOURCE_ONLY_PROVISIONAL' and r.comparison_release=='ONLY_VALID_RECOMPUTED_REFERENCE_METRIC','METRIC_WITHHELD '+id);return id

def open_release(d,fixture):
 d=Path(d);r=load(d/'receipt.json')
 if fixture:
  req(r['status']=='TEST_ONLY_PASS','FIXTURE_ONLY');req(r['scope']==SCOPE and r['production_authorized'] is False and r['combined_denominator_authorized'] is False,'FIXTURE_SCOPE');req(r['context_sha256']==context(),'FIXTURE_CONTEXT_MISMATCH');req(all(sha(d/k)==v for k,v in r['output_sha256'].items()),'FIXTURE_HASH_MISMATCH')
 else:r,_=verify_release(d)
 req(r['context_sha256']==context(),'CONTEXT_MISMATCH');return r

def load_season(d,r,y):
 base=Path(d)/f'season={y}';p=pd.read_csv(base/'enhanced_players.csv',dtype={'player_id':str,'team_id':str},low_memory=False);t=pd.read_csv(base/'film_review_topics.csv',dtype={'player_id':str,'team_id':str});ref=pd.read_csv(base/'reference_verification.csv');sc=next(x for x in r['seasons'] if x['api_season']==y)
 req(len(p)==sc['players'] and p.wx_native_exposure_eligible.sum()==sc['eligible'] and len(ref)==sc['references'] and len(t)==sc['film_topic_records'],'FEED_COUNT_MISMATCH');req(not p.duplicated(KEY).any() and p[KEY].notna().all().all(),'PLAYER_KEY_CONFLICT');req(p.api_season.eq(y).all() and p.wx_source_run_id.eq(r['source_run_id']).all(),'PLAYER_VINTAGE_MISMATCH');req(p.wx_production_authorized.eq(False).all() and p.wx_combined_denominator_authorized.eq(False).all() and p.wx_game_set_verified.eq(False).all() and p.wx_role_status.eq('UNCONFIRMED').all() and p.wx_confirmed_primary_role.isna().all() and p.wx_confirmed_role_share.isna().all(),'PLAYER_SCOPE_VIOLATION');req(p.loc[~p.wx_native_exposure_eligible,[c for c in p if c.startswith('wx_') and c.endswith('_pctile')]].isna().all().all(),'INELIGIBLE_RANK');req(not ref.duplicated(['kind','group','metric']).any() and ref.source_run_id.eq(r['source_run_id']).all() and ref.api_season.eq(y).all(),'REFERENCE_CONFLICT');req(not t.duplicated(KEY+['skill','component']).any() and t.source_run_id.eq(r['source_run_id']).all() and t.confirmed_capability.eq(False).all() and t.evidence_type.eq('MODELED_COMPONENT_FILM_QUESTION').all(),'TOPIC_SCOPE_OR_DUPLICATE');req(p.retrieval_utc.eq(sc['retrieval_utc']).all(),'RETRIEVAL_DRIFT')
 t=t.merge(p[KEY+['position_group','wx_native_exposure_eligible','fingerprint_possessions']],on=KEY,how='left',validate='many_to_one');req(t.wx_native_exposure_eligible.eq(True).all() and np.allclose(t.source_possessions,t.fingerprint_possessions,rtol=0,atol=1e-9),'TOPIC_PARENT_OR_EXPOSURE');refs=ref.set_index(['kind','group','metric']);reg=registry()
 for v in t.itertuples(index=False):
  spec=RULES['strength_components'].get(v.skill);req(spec and spec['component']==v.component and spec['tag']==v.film_review_topic,'TOPIC_RULE_DRIFT');req(v.value_per100>0 and 75<=v.position_pctile<=100 and v.exact_n>=POL['min_peer_n'],'TOPIC_RULE_VIOLATION');check_ref(refs,'skill',v.position_group,f'skill:{v.skill}:{v.component}',int(v.exact_n));admitted(reg,f'ESPN_D1_SKILL:skill_impact_{v.component}_per100:{v.skill}:{v.component}:native')
 return p,t,refs

def check_ref(ref,kind,group,metric,n=None):
 k=(kind,group,metric)
 if k not in ref.index:return False if n is None else req(False,'REFERENCE_MISSING')
 q=ref.loc[k];ok=bool(q.valid==True and q.stored_valid==True and q.quantiles_match==True and q.stored_percentile_match==True and q.exact_n==q.stored_n and q.exact_n>=POL['min_peer_n'])
 if n is not None:req(ok and q.exact_n==n,'REFERENCE_NOT_ADMITTED');return int(q.exact_n)
 return int(q.exact_n) if ok else None

def sig_base(z,r,old,kind):
 return dict(api_season=int(z.api_season),player_id=z.player_id,team_id=z.team_id,player=z.DISPLAY_NAME,team=z.TEAM_NAME,position=z.position_group,signal=kind,prior_run=old['source_run_id'],current_run=r['source_run_id'],prior_receipt_sha256=old['_hash'],current_receipt_sha256=r['_hash'],prior_retrieval=old['_retrieval'],current_retrieval=z.retrieval_utc,games=int(z.fingerprint_games),minutes=float(z.fingerprint_minutes),source_possessions=float(z.fingerprint_possessions),prior_games=None,prior_source_possessions=None,metric_ids=None,evidence=None,film_question=None,scope=SCOPE,confirmed_capability=False,production_authorized=False,combined_denominator_authorized=False)

def population(p,q,y):
 # exact key; entry/exit is not proof of transfer
 cols=KEY+['DISPLAY_NAME','TEAM_NAME','wx_native_exposure_eligible','fingerprint_games','fingerprint_minutes','fingerprint_possessions'];m=p[cols].merge(q[cols],on=KEY,how='outer',suffixes=('_old','_new'),indicator=True,validate='one_to_one');both=m._merge.eq('both');a=m.wx_native_exposure_eligible_old.eq(True);b=m.wx_native_exposure_eligible_new.eq(True);m['transition']=np.select([both&~a&b,both&a&~b,both&a&b,both&~a&~b,m._merge.eq('right_only'),m._merge.eq('left_only')],['GAINED','LOST','BOTH','NEITHER','ENTERED_OR_CHANGED_TEAM','EXITED_OR_CHANGED_TEAM'],default='UNKNOWN');req(not m.transition.eq('UNKNOWN').any(),'TRANSITION_UNCLASSIFIED');counts=m.transition.value_counts().to_dict();s=dict(api_season=y,old_rows=len(p),new_rows=len(q),old_eligible=int(a.sum()),new_eligible=int(b.sum()),matched=int(both.sum()),both_eligible=int((both&a&b).sum()),gained=int((both&~a&b).sum()),lost=int((both&a&~b).sum()),entered=int(m._merge.eq('right_only').sum()),exited=int(m._merge.eq('left_only').sum()),entered_eligible=int((m._merge.eq('right_only')&b).sum()),exited_eligible=int((m._merge.eq('left_only')&a).sum()),transition_counts=counts);req(s['new_rows']==s['old_rows']+s['entered']-s['exited'] and s['new_eligible']==s['old_eligible']+s['gained']-s['lost']+s['entered_eligible']-s['exited_eligible'],'TRANSITION_RECONCILIATION');return s,m

def signal_rows(p,q,t,u,pr,qr,a,b,reg):
 # Only changed source vintage, within reviewed current season. Require positive game and possession movement and stable identity/position/context definitions.
 prev=p.set_index(['player_id','team_id']); cur=q.set_index(['player_id','team_id']); prior_topics=set(zip(t.player_id,t.team_id,t.skill,t.component)); new_topics=u.groupby(['player_id','team_id'],sort=False); result=[]; excluded={}
 for key,z0 in cur.iterrows():
  if key not in prev.index or not z0.wx_native_exposure_eligible:continue
  o=prev.loc[key];z=type('R',(),dict(z0.to_dict(),player_id=key[0],team_id=key[1]))()
  if not all(pd.notna(o[c]) and o[c]==z0[c] for c in ['feature_version','derived_rate_model','peer_output_population','position_group']):excluded['definition_or_position_change']=excluded.get('definition_or_position_change',0)+1;continue
  if not (z0.fingerprint_games>o.fingerprint_games and z0.fingerprint_possessions>o.fingerprint_possessions and z0.fingerprint_minutes>=o.fingerprint_minutes):excluded['no_positive_exposure_change']=excluded.get('no_positive_exposure_change',0)+1;continue
  new=not bool(o.wx_native_exposure_eligible)
  def base(kind):
   s=sig_base(z,b,a,kind);s.update(prior_games=int(o.fingerprint_games),prior_source_possessions=float(o.fingerprint_possessions));return s
  if key in new_topics.groups:
   for v in new_topics.get_group(key).itertuples(index=False):
    if not new and (key[0],key[1],v.skill,v.component) in prior_topics:continue
    s=base('NEWLY_ELIGIBLE_MODELED_TOPIC' if new else 'NEW_QUALIFYING_MODELED_TOPIC');s['metric_ids']=[admitted(reg,f'ESPN_D1_SKILL:skill_impact_{v.component}_per100:{v.skill}:{v.component}:native')];s['evidence']={'skill':v.skill,'component':v.component,'topic':v.film_review_topic,'value_per100_source_possessions':float(v.value_per100),'position_pctile':float(v.position_pctile),'exact_n':int(v.exact_n),'prior_topic_present':False,'prior_value':None,'current_table':f'season={z.api_season}/film_review_topics.csv','reference_metric':f'skill:{v.skill}:{v.component}'};s['film_question']='Does the modeled '+v.film_review_topic.lower()+' contribution reflect repeatable actions in context? Check actual film and independently admitted game evidence.';result.append(s)
  if new:continue
  metrics=[('EFG','efg',0,150),('usage_pct','usage',0,100),('turnover_pct_display','tov',0,100)];ev={};ids=[]
  for col,metric,lo,hi in metrics:
   if not(pd.notna(o[col]) and pd.notna(z0[col]) and lo<=o[col]<=hi and lo<=z0[col]<=hi):break
   n1=check_ref(pr,'position',o.position_group,metric);n2=check_ref(qr,'position',z0.position_group,metric)
   if not(n1 and n2):break
   ids.append(admitted(reg,f'ESPN_D1_PLAYER:{col}:all:base:native'));ev[col]={'old':float(o[col]),'new':float(z0[col]),'delta_pp':float(z0[col]-o[col]),'old_n':n1,'new_n':n2,'reference_metric':metric}
  if len(ev)!=3:continue
  e=ev['EFG']['delta_pp'];us=ev['usage_pct']['delta_pp'];tv=ev['turnover_pct_display']['delta_pp'];kinds=[]
  if e>=POL['min_efg_change_pp'] and tv<=POL['max_stable_turnover_change_pp']:kinds.append('EFFICIENCY_AND_DISCIPLINE')
  if us>=POL['min_usage_change_pp'] and e>=0 and tv<=POL['max_stable_turnover_change_pp']:kinds.append('RESPONSIBILITY_WITH_STABLE_COST')
  if us>=POL['min_usage_change_pp'] and tv>=POL['min_turnover_increase_pp']:kinds.append('RESPONSIBILITY_COST_REVIEW')
  for k in kinds:
   s=base(k);s['metric_ids']=ids;s['evidence']={'displayed_native_metrics':ev,'current_table':f'season={z.api_season}/enhanced_players.csv','note':'Display usage/turnover are not verified conventional USG/TOV%; eFG is native displayed scale. Source snapshots are cumulative.'};s['film_question']='Verify game-level shooting and turnover counts, responsibility and opponent context; does this pattern persist beyond the latest added games?';result.append(s)
 return result,excluded

SIGNAL_FIELDS=['api_season','player_id','team_id','player','team','position','signal','prior_run','current_run','prior_receipt_sha256','current_receipt_sha256','prior_retrieval','current_retrieval','games','minutes','source_possessions','prior_games','prior_source_possessions','metric_ids','evidence','film_question','scope','confirmed_capability','production_authorized','combined_denominator_authorized']
TRANS_FIELDS=KEY+['transition','DISPLAY_NAME_old','TEAM_NAME_old','DISPLAY_NAME_new','TEAM_NAME_new','wx_native_exposure_eligible_old','wx_native_exposure_eligible_new','fingerprint_games_old','fingerprint_games_new','fingerprint_minutes_old','fingerprint_minutes_new','fingerprint_possessions_old','fingerprint_possessions_new']
def pick_referrals(s):
 # deterministic breadth: 1 per lane first, distinct player/team when possible; no ranking by magnitude
 used=set();teams=set();out=[]
 for kind in POL['selection_order']:
  candidates=[v for v in s if v['signal']==kind and (v['player_id'],v['team_id']) not in used];candidates.sort(key=lambda v:(v['team_id'] in teams,v['team'],v['player'],v['player_id'],json.dumps(v['evidence'],sort_keys=True)))
  if candidates:
   v=candidates[0];out.append(v);used.add((v['player_id'],v['team_id']));teams.add(v['team_id'])
  if len(out)>=POL['max_referrals']:break
 return out

def build(current,out,prior=None,*,fixture=False):
 current,out=Path(current).resolve(),Path(out).resolve();req(not out.exists(),'FEED_OUTPUT_EXISTS');req(not out.is_relative_to(current),'FEED_INSIDE_RELEASE');b=open_release(current,fixture);b['_hash']=sha(current/'receipt.json');a=open_release(prior,fixture) if prior else None
 if a:
  req(a['source_run_id']<b['source_run_id'],'FEED_COMPARISON_NOT_NEWER');a['_hash']=sha(Path(prior)/'receipt.json');req(not out.is_relative_to(Path(prior).resolve()),'FEED_INSIDE_BASELINE')
 reg=registry();summ=[];trans=[];signals=[];exclusions={};out.parent.mkdir(parents=True,exist_ok=True);tmp=Path(tempfile.mkdtemp(prefix='.feed-',dir=out.parent))
 try:
  for y in (2025,2026):
   q,u,qr=load_season(current,b,y);sc=next(x for x in b['seasons'] if x['api_season']==y);s=dict(sc,academic_season_end=y+1,prior_available=bool(a),vintage_changed=None)
   if a:
    p,t,pr=load_season(prior,a,y);prevsc=next(x for x in a['seasons'] if x['api_season']==y);a['_retrieval']=prevsc['retrieval_utc'];s['prior_retrieval_utc']=a['_retrieval'];s['vintage_changed']=sc['retrieval_utc']!=a['_retrieval'];req(pd.Timestamp(sc['retrieval_utc'])>=pd.Timestamp(a['_retrieval']),'RETRIEVAL_REGRESSION');pop,m=population(p,q,y);s.update(pop);trans.extend(rows(m.loc[~m.transition.isin(['BOTH','NEITHER']),TRANS_FIELDS]));
    if not s['vintage_changed']:
     req(pop['gained']==pop['lost']==pop['entered']==pop['exited']==0,'UNCHANGED_VINTAGE_POPULATION_CONFLICT')
     cols=KEY+['fingerprint_games','fingerprint_minutes','fingerprint_possessions','EFG','usage_pct','turnover_pct_display','fingerprint_impact_total_per100'];req(p[cols].sort_values(KEY).reset_index(drop=True).equals(q[cols].sort_values(KEY).reset_index(drop=True)),'UNCHANGED_VINTAGE_VALUE_CONFLICT')
    if y==POL['current_api_season'] and s['vintage_changed']:signals,exclusions=signal_rows(p,q,t,u,pr,qr,a,b,reg)
   summ.append(s)
  signals.sort(key=lambda v:(v['signal'],v['team_id'],v['player_id'],json.dumps(v['evidence'],sort_keys=True)));refs=pick_referrals(signals)
  counts=pd.Series([v['signal'] for v in signals],dtype=str).value_counts().to_dict(); summary=dict(schema=POL['version'],status='TEST_ONLY_FEED' if fixture else 'STAGED_PROVISIONAL_FEED',source_run_id=b['source_run_id'],source_release_id=b['release_id'],source_receipt_sha256=b['_hash'],source_commit=b['source_commit'],source_manifest_sha256=b['source_manifest_sha256'],prior_run_id=a['source_run_id'] if a else None,prior_release_id=a['release_id'] if a else None,prior_receipt_sha256=a['_hash'] if a else None,comparison_status='DESCRIPTIVE_CUMULATIVE' if a else 'NO_PRIOR_ACCEPTED_RELEASE',scope=SCOPE,production_authorized=False,combined_denominator_authorized=False,confirmed_capability=False,metric_registry_sha256=sha(REG),policy_sha256=sha(ROOT/'config/intelligence_policy.json'),source_url=REPO,warning=WARNING,seasons=summ,signal_counts=counts,signal_player_count=len({(v['player_id'],v['team_id']) for v in signals}),referrals=len(refs),exclusions=exclusions,selection='One per available lane in policy order, avoid repeated team when possible, alphabetical team/player; not a ranking.',withheld=['box score metrics and matched-window growth','game sensitivity and opponent adjustment','lineup/WOWY','confirmed roles and role shares','draft eligibility and outcome predictions'])
  tables={name:table(tmp,name,rs,fields) for name,rs,fields in [('transitions',trans,TRANS_FIELDS),('signals',signals,SIGNAL_FIELDS),('referrals',refs,SIGNAL_FIELDS)]};summary['tables']=tables;put(tmp/'summary.json',jbytes(summary));put(tmp/'summary.csv',csvbytes([{'api_season':s['api_season'],'players':s['players'],'eligible':s['eligible'],'prior_available':s['prior_available'],'vintage_changed':s['vintage_changed'],'gained':s.get('gained'),'lost':s.get('lost'),'entered':s.get('entered'),'exited':s.get('exited')} for s in summ],['api_season','players','eligible','prior_available','vintage_changed','gained','lost','entered','exited'])); verify_feed(tmp);os.rename(tmp,out);return summary
 finally:
  if tmp.exists():shutil.rmtree(tmp)

def verify_feed(out):
 out=Path(out);s=load(out/'summary.json');req(s['scope']==SCOPE and s['production_authorized'] is False and s['combined_denominator_authorized'] is False,'FEED_SCOPE');seen={'summary.json','summary.csv'};sf=['api_season','players','eligible','prior_available','vintage_changed','gained','lost','entered','exited'];req(csvbytes([{k:v.get(k) for k in sf} for v in s['seasons']],sf)==(out/'summary.csv').read_bytes(),'SUMMARY_CSV_MISMATCH')
 def verified(d,item):
  n=item['path'];p=d/n;req(p.resolve().is_relative_to(out.resolve()) and p.is_file() and not p.is_symlink(),'FEED_PATH');req(p.stat().st_size==item['bytes']<=LIMIT and sha(p)==item['sha256'],'FEED_HASH_OR_SIZE');seen.add(str(p.relative_to(out)));return p
 for name,ix in s['tables'].items():
  ind=load(verified(out,ix));d=out/name;total=0;pages=0
  for i in ind['page_indexes']:
   for page in load(verified(d,i)):
    a=load(verified(d,page['json']));c=list(csv.DictReader(verified(d,page['csv']).open(newline='')));req(len(a)==len(c)==page['rows'],'FEED_ROW_COUNT');req(csvbytes(a,ind['fields'])== (d/page['csv']['path']).read_bytes(),'FEED_JSON_CSV_MISMATCH');total+=len(a);pages+=1
  req(total==ind['rows']==ix['rows'] and pages==ind['pages']==ix['pages'],'FEED_MANIFEST_COUNT')
 req(seen=={str(p.relative_to(out)) for p in out.rglob('*') if p.is_file()},'UNEXPECTED_FEED_FILE');req(all((out/p).stat().st_size<=LIMIT for p in seen),'FEED_SIZE');return {'files':len(seen),'max_bytes':max((out/p).stat().st_size for p in seen),'status':'FEED_INTEGRITY_PASS'}

def from_store(current,store,out):
 current,store,out=map(Path,(current,store,out));r,_=verify_release(current);s=pointer(store)
 if s:
  req(r['context_sha256']==s['context_sha256'],'CONTEXT_CHANGE_REQUIRES_REVIEW');req(time_of(r['source_run_id'])>=time_of(s['high_water_run_id']),'SOURCE_REGRESSION')
  if r['source_run_id']==s['high_water_run_id']:
   match=[x for x in s['history'] if x['source_run_id']==r['source_run_id']][-1];old,_=verify_release(store/'releases'/match['release_id'],match['receipt_sha256']);req(same_source(r,old),'SAME_RUN_CONFLICT');return {'status':'NO_CHANGE','source_run_id':r['source_run_id'],'accepted_release_id':s['release_id'],'revision':s['revision'],'fresh_referrals':False}
 return build(current,out,store/'releases'/s['release_id'] if s else None)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--current',required=True);p.add_argument('--prior');p.add_argument('--store');p.add_argument('--out',required=True);p.add_argument('--fixture',action='store_true');a=p.parse_args();req(not(a.store and (a.prior or a.fixture)),'INVALID_FEED_MODE');r=from_store(a.current,a.store,a.out) if a.store else build(a.current,a.out,a.prior,fixture=a.fixture);print(json.dumps(r,indent=2))
