"""Exact player/team/season joins; no inferred transfers or causal growth."""
from pathlib import Path
import argparse,json
import numpy as np,pandas as pd
from runner import req,dump,sha,KEY
from state import verify_release
COLS=KEY+['DISPLAY_NAME','TEAM_NAME','fingerprint_games','fingerprint_minutes','fingerprint_possessions','wx_native_exposure_eligible','position_group','role_peer_group','wx_context_peer_group','usage_pct','EFG','turnover_pct_display','fingerprint_impact_total_per100','wx_efg_position_pctile','wx_total_position_pctile','wx_total_position_n','wx_film_review_topics','feature_version','derived_rate_model','peer_output_population','retrieval_utc']
INTERPRET='Cumulative snapshot movement, not matched-window growth; unknown provider model version and game set'
def compare(old,new,out,*,fixture=False):
 old,new,out=map(Path,(old,new,out));out.mkdir(parents=True,exist_ok=False)
 if fixture:
  a=json.loads((old/'receipt.json').read_text());b=json.loads((new/'receipt.json').read_text());req(a['status']==b['status']=='TEST_ONLY_PASS','FIXTURE_ONLY')
  for d,r in [(old,a),(new,b)]:req(all(sha(d/k)==v for k,v in r['output_sha256'].items()),'FIXTURE_HASH_MISMATCH')
 else:a,_=verify_release(old);b,_=verify_release(new)
 req(a['context_sha256']==b['context_sha256'],'COMPARISON_CONTEXT_CHANGED');req(b['source_run_id']>a['source_run_id'],'COMPARISON_RUN_NOT_NEWER');comp=[];sums=[]
 for y in [2025,2026]:
  # Nullable string IDs keep identity exact; numeric comparisons stay native.
  p,q=[pd.read_csv(d/f'season={y}/enhanced_players.csv',dtype={'player_id':str,'team_id':str},low_memory=False) for d in (old,new)];m=p[COLS].merge(q[COLS],on=KEY,how='outer',suffixes=('_old','_new'),indicator=True,validate='one_to_one');paired=m._merge.eq('both');compatible=paired.copy()
  for c in ['feature_version','derived_rate_model','peer_output_population']:compatible &= m[c+'_old'].notna()&m[c+'_old'].eq(m[c+'_new'])
  e1=m.wx_native_exposure_eligible_old.eq(True);e2=m.wx_native_exposure_eligible_new.eq(True);eligible=compatible&e1&e2
  for c in ['fingerprint_games','fingerprint_minutes','fingerprint_possessions','usage_pct','EFG','turnover_pct_display','fingerprint_impact_total_per100']:m[c+'_delta']=(m[c+'_new']-m[c+'_old']).where(compatible if c in ['fingerprint_games','fingerprint_minutes','fingerprint_possessions'] else eligible)
  for c in ['wx_efg_position_pctile','wx_total_position_pctile']:m[c+'_delta']=(m[c+'_new']-m[c+'_old']).where(eligible&m.position_group_old.eq(m.position_group_new))
  m['comparison_disposition']=m._merge.astype(str);m['both_eligible_compatible']=eligible;m['eligibility_transition']=np.select([paired&~e1&e2,paired&e1&~e2,paired&e1&e2,paired&~e1&~e2,m._merge.eq('right_only'),m._merge.eq('left_only')],['GAINED','LOST','BOTH','NEITHER','ENTERED_OR_CHANGED_TEAM','EXITED_OR_CHANGED_TEAM'],default='UNKNOWN');m['interpretation']=INTERPRET;comp.append(m);sums.append(dict(api_season=y,old_rows=len(p),new_rows=len(q),same_team_matched=int(paired.sum()),both_eligible_compatible=int(eligible.sum()),gained=int((paired&~e1&e2).sum()),lost=int((paired&e1&~e2).sum()),entered=int(m._merge.eq('right_only').sum()),exited=int(m._merge.eq('left_only').sum()),entered_eligible=int((m._merge.eq('right_only')&e2).sum()),exited_eligible=int((m._merge.eq('left_only')&e1).sum())))
 pd.concat(comp,ignore_index=True).to_csv(out/'snapshot_change_ledger.csv',index=False);pd.DataFrame(sums).to_csv(out/'snapshot_change_summary.csv',index=False);rec=dict(status='TEST_ONLY_COMPARISON' if fixture else 'PROVISIONAL_COMPARISON',prior_run=a['source_run_id'],current_run=b['source_run_id'],prior_receipt_sha256=sha(old/'receipt.json'),current_receipt_sha256=sha(new/'receipt.json'),interpretation=INTERPRET,summary=sums,output_sha256={p.name:sha(p) for p in out.glob('*.csv')});dump(out/'comparison_receipt.json',rec);return rec
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--old',required=True);p.add_argument('--new',required=True);p.add_argument('--out',required=True);p.add_argument('--fixture',action='store_true');a=p.parse_args();print(json.dumps(compare(a.old,a.new,a.out,fixture=a.fixture),indent=2))
