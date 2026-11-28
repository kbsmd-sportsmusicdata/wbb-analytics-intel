#!/usr/bin/env python3
"""v0.2 archive-backed native release. v0.1 logic reconstructed from prior chat; no external writes."""
import argparse, hashlib, json, zipfile, pathlib, datetime as dt, shutil
import numpy as np,pandas as pd

P=pathlib.Path(__file__).parent
KEY=['api_season','player_id','team_id'];FILES=['player_peer_features','player_skill_peer_features','peer_benchmark_reference']
RULE_SHA='d411fe5bd5b4e984d5e691667259306a908667c171e468667aa2b84f1a079228'
EXPECTED_MEMBER={'data/reference/sdv/wbb_team_crosswalk_2026.csv':'c19a62d14033bb2322cf0ed2e12daf3bc36a7e2fd605d9906fa752ed18b0cf61','data/reference/sdv/wbb_team_crosswalk_2027.csv':'5ef8e1cbda8adb664c377535329b991f2036882ba65ee8f67990323d8630c8ea','data/reference/sdv/d1_membership_overrides.csv':'a51f0417718b821856720c7363345ccb4483af3742cefda94695773a9b27413b'}
CAUTIONS=['Membership based on supplied SDV and two official historical overrides; NCAA team IDs not provided. Unknown teams excluded, not labeled D2/D3. D1 affiliation is not NCAA championship eligibility.','D1 raw league rank fields use all available D1 raw skill values without Phase 2 exposure gating; legacy computed_*_league_pctile remains provider-wide.','Current season comparisons remain provisional; functional candidates require film review.','Source metrics may reflect games against non-D1 opponents; no game-level schedule adjustment.']
sha=lambda b:hashlib.sha256(b).hexdigest()
def dump(p,d):p.write_text(json.dumps(d,indent=2,default=str)+'\n')
def rank_exact(v,g,gate):
 v=pd.to_numeric(v,errors='coerce').replace([np.inf,-np.inf],np.nan);ok=gate&v.notna()&g.notna();v=v.where(ok);g=g.where(ok);n=v.groupby(g).transform('count');distinct=v.groupby(g).transform('nunique');release=ok&n.ge(30)&distinct.gt(1);return v.groupby(g).rank(method='average',pct=True).mul(100).where(release),n.where(ok),np.select([~ok,n.lt(30),distinct.le(1)],['INELIGIBLE_OR_MISSING','INSUFFICIENT_PEERS','CONSTANT_REFERENCE'],default='PROVISIONAL')
def validate(p,s,r,y,run,refid,rules):
 assert p[KEY].notna().all().all() and s[KEY+['skill']].notna().all().all()
 assert set(s.skill.unique())=={'2pt','2ptShooting','3pt','3ptShooting','assist','badpass','corner','cutting','driving','fade','fastbreak','floating','foul','freethrow','hook','layup','mid','putback','rebound','rim','turnover'}
 assert p.player_id.is_unique and not p.duplicated(KEY).any() and not s.duplicated(KEY+['skill']).any()
 assert len(s)==21*len(p) and s.skill.nunique()==21 and s.groupby(KEY).size().eq(21).all()
 for d in [p,s]:assert d.api_season.eq(y).all() and d.peer_source_run_id.eq(run).all() and d.is_ncaa_d1.eq(True).all()
 assert r.api_season.eq(y).all() and r.source_snapshot_id.eq(run).all() and r.source_reference_id.eq(refid).all()
 assert p.retrieval_utc.nunique()==s.retrieval_utc.nunique()==1 and p.retrieval_utc.iloc[0]==s.retrieval_utc.iloc[0] and r.source_retrieved_utc.eq(p.retrieval_utc.iloc[0]).all()
 lim=rules['eligibility'][str(y)]
 gate=(p.is_ncaa_d1.eq(True)&p.identity_consistency_status.eq('Agreement')&p.position_group.notna()&~p.position_group.isin(rules['excluded_positions'])&p.GAMES_PLAYED.ge(lim['games'])&p.fingerprint_games.ge(lim['games'])&p.fingerprint_minutes.ge(lim['minutes'])&p.fingerprint_possessions.ge(lim['possessions'])&~p.feature_qa_flags.fillna('').str.contains('GAME_COUNT_REVIEW|MINUTES_RECONCILIATION_REVIEW'))
 assert gate.eq(p.d1_benchmark_eligible).all() and gate.eq(p.position_benchmark_eligible).all()
 sm=s.merge(p[KEY+['position_group','fingerprint_possessions']].assign(_gate=gate),on=KEY,validate='many_to_one');assert len(sm)==len(s) and np.allclose(sm.source_possessions,sm.fingerprint_possessions,rtol=0,atol=0) and sm._gate.eq(sm.d1_benchmark_eligible).all()
 assert not r.duplicated(['comparison_kind','comparison_group','metric']).any() and r.minimum_peer_n.eq(30).all()
 expected={(k,g,m) for k,groups,metrics in [('position',rules['position_groups'],list(rules['metrics'])),('role',[x+' | '+b for x in rules['position_groups'] for b in ['Lower usage','Typical usage','Higher usage']],rules['role_metrics']),('skill',rules['position_groups'],['skill:'+x+':'+c for x in sorted(s.skill.unique()) for c in ['off','def','total']])] for g in groups for m in metrics};assert expected==set(zip(r.comparison_kind,r.comparison_group,r.metric))
 rec=[];topics=[]
 pp={g:z for g,z in p[gate].groupby("position_group")}; rp={g:z for g,z in p[gate].groupby("role_peer_group")}; sp={g:z for g,z in sm[sm._gate].groupby(["position_group","skill"])}
 for rr in r.itertuples(index=False):
  k,g,m,col=rr.comparison_kind,rr.comparison_group,rr.metric,rr.source_column
  if k=='skill':
   _,sk,component=m.split(':');assert col==f'skill_impact_{component}_per100';z=sp.get((g,sk),sm.iloc[:0]);orig=f'skill_{component}_per100_position_pctile'
  else:
   spec=rules['metrics'][m];assert col==spec['column'];z=(pp if k=='position' else rp).get(g,p.iloc[:0]);orig=f'{m}_{k}_pctile'
  v=pd.to_numeric(z[col],errors='coerce').replace([np.inf,-np.inf],np.nan)
  if k!='skill':
   if spec['min'] is not None:v=v.where(v.ge(spec['min']))
   if spec['max'] is not None:v=v.where(v.le(spec['max']))
  v=v.dropna();n=len(v);valid=g!='Unknown' and not g.startswith('Unknown |') and n>=30 and v.nunique()>1
  assert n==rr.eligible_n and valid==bool(rr.valid),(y,k,g,m,n,rr.eligible_n,valid,rr.valid)
  if valid:
   assert all(np.isclose(v.quantile(q),getattr(rr,c),rtol=1e-8,atol=1e-8) for q,c in [(0.1,'q10'),(.25,'q25'),(.5,'q50'),(.75,'q75'),(.9,'q90')]),(y,k,g,m,'quantiles')
   ranks=100*v.rank(method='average')/n;assert np.allclose(ranks,z.loc[v.index,orig],rtol=1e-8,atol=1e-8),(y,k,g,m,'percentiles')
   if k=='skill' and sk in rules['strength_components'] and component==rules['strength_components'][sk]['component']:
    keep=v.gt(0)&ranks.ge(rules['strength_percentile']);q=z.loc[v.index[keep],KEY+['skill','source_possessions']].copy();q['component']=component;q['value_per100']=v[keep];q['position_pctile']=ranks[keep];q['exact_n']=n;q['film_review_topic']=rules['strength_components'][sk]['tag'];topics.append(q)
  rec.append(dict(source_run_id=run,api_season=y,kind=k,group=g,metric=m,source_column=col,exact_n=n,stored_n=rr.eligible_n,valid=valid,stored_valid=bool(rr.valid),quantiles_match=True if valid else None,stored_percentile_match=True if valid else None))
 rec=pd.DataFrame(rec);t=pd.concat(topics,ignore_index=True) if topics else pd.DataFrame(columns=KEY+['skill','source_possessions','component','value_per100','position_pctile','exact_n','film_review_topic']);t['evidence_type']='MODELED_COMPONENT_FILM_QUESTION';t['confirmed_capability']=False;t['source_run_id']=run
 o=p.copy();o['wx_native_exposure_eligible']=gate;o['wx_source_run_id']=run;o['wx_academic_season_end']=y+1;o['wx_release_scope']='NATIVE_PROVISIONAL';o['wx_model_version']='UNKNOWN_NOT_EXPOSED';o['wx_game_set_verified']=False;o['wx_combined_denominator_authorized']=False;o['wx_production_authorized']=False;o['wx_role_status']='UNCONFIRMED';o['wx_confirmed_primary_role']=None;o['wx_confirmed_role_share']=np.nan
 usage=p.role_peer_group.where(gate&p.usage_pct.between(0,100)&~p.usage_role_band.eq('Unknown')&~p.role_peer_group.eq('Unavailable'));assisted=p.fingerprint_assisted_rate.between(0,1)&p.assisted_rate_pct.notna()&~p.creation_context.eq('Unknown');o['wx_assisted_context']=p.creation_context.replace({'More self-created':'Lower assisted-rate context','Mostly assisted':'Higher assisted-rate context','Mixed':'Mixed assisted-rate context'});o['wx_context_peer_group']=(usage+' / '+o.wx_assisted_context).where(assisted)
 cf=p.conference_name.map(lambda x:'POWER_FOUR' if x in ['Atlantic Coast Conference','Big Ten Conference','Big 12 Conference','Southeastern Conference'] else 'BIG_EAST' if x=='Big East Conference' else 'OTHER_D1' if pd.notna(x) and str(x).strip() and str(x).lower() not in ['unknown','unavailable','none'] else None);o['wx_conference_group']=cf
 groups={'population':pd.Series('D1 eligible',index=p.index),'position':p.position_group,'usage':usage,'context':o.wx_context_peer_group,'conference_position':(cf+' / '+p.position_group).where(cf.notna())}
 for label,col in [('efg','EFG'),('off','fingerprint_impact_off_per100'),('def','fingerprint_impact_def_per100'),('total','fingerprint_impact_total_per100')]:
  v=pd.to_numeric(p[col],errors='coerce');v=v.where(v.between(0,150)) if label=='efg' else v
  for name,g in groups.items():
   pct,n,status=rank_exact(v,g,gate);prefix=f'wx_{label}_{name}';o[prefix+'_pctile']=pct;o[prefix+'_n']=n;o[prefix+'_status']=status
 o=o.merge(t.groupby(KEY).film_review_topic.agg(lambda x:'; '.join(sorted(set(x)))).rename('wx_film_review_topics'),on=KEY,how='left',validate='one_to_one');o['wx_film_review_topics']=o.wx_film_review_topics.fillna('');assert len(o)==len(p) and o.loc[~o.wx_native_exposure_eligible,[c for c in o if c.startswith('wx_') and c.endswith('_pctile')]].isna().all().all()
 return o,t,rec
