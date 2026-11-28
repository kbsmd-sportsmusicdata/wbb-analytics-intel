"""Frozen fixture regression: compare real PyArrow results to v0.2 semantic outputs.
Exact hashes are recorded; numeric serialization may differ across readers/runtimes.
A semantic comparison checks every cell, key/order, missingness and numeric tolerance.
"""
from pathlib import Path
import argparse,csv,hashlib,io,json,zipfile,tempfile
import pandas as pd,numpy as np
from runner import Source, stage, req, dump, sha, fingerprint
RUNS=('20261126T085846Z','20261128T003152Z')
FILES=[f'season={y}/{f}.csv' for y in (2025,2026) for f in ('enhanced_players','film_review_topics','reference_verification')]
def compare_csv(actual,expected):
 # Read as strings to avoid silent normalization of identifiers, categories, blanks or literal NA.
 a=pd.read_csv(actual,dtype=str,keep_default_na=False);b=pd.read_csv(io.BytesIO(expected),dtype=str,keep_default_na=False)
 req(a.shape==b.shape and a.columns.tolist()==b.columns.tolist(),'CSV_SHAPE_OR_COLUMNS');diff=[];count=0
 for k in a.columns:
  x,y=a[k],b[k];req(x.eq('').equals(y.eq('')),'MISSINGNESS_MISMATCH '+k);neq=x.ne(y)
  if neq.any():
   # Numeric values only when the entire nonblank column can be parsed; IDs, codes and counts must remain exact.
   req(not (k.endswith('_id') or k.lower().endswith('id') or k.endswith('_n') or k in ('api_season','exact_n','stored_n','wx_academic_season_end')),'KEY_OR_COUNT_MISMATCH '+k)
   xx=pd.to_numeric(x[x.ne('')],errors='coerce');yy=pd.to_numeric(y[y.ne('')],errors='coerce')
   req(xx.notna().all() and yy.notna().all() and np.isfinite(xx).all() and np.isfinite(yy).all() and np.allclose(xx,yy,rtol=1e-10,atol=1e-10),'VALUE_MISMATCH '+k);diff.append(k);count+=int(neq.sum())
 return {'rows':len(a),'columns':len(a.columns),'semantic_match':True,'numeric_format_columns':diff,'numeric_format_cells':count}
def verify(source,v02,out,reader='pyarrow'):
 out=Path(out);out.mkdir(parents=True,exist_ok=False);rows=[]
 with zipfile.ZipFile(v02) as z:
  prefix=z.namelist()[0].split('/')[0]+'/';manifest=json.loads(z.read(prefix+'package_manifest.json'));req(all(hashlib.sha256(z.read(prefix+k)).hexdigest()==v for k,v in manifest.items()),'REFERENCE_PACKAGE_CORRUPT')
  for run in RUNS:
   src=Source(archive=source,fixture_run=run if run==RUNS[0] else None)
   try:r=stage(src,out/run,reader=reader)
   finally:src.close()
   prefix2=prefix+'analysis/releases/'+run+'/';old=json.loads(z.read(prefix2+'receipt.json'));req(r['seasons']==old['seasons'],'SEASON_COUNTS_CHANGED');req(r['source_input_sha256']==old['source_input_sha256'],'FIXTURE_INPUT_CHANGED');
   for f in FILES:
    exp=z.read(prefix2+f);req(hashlib.sha256(exp).hexdigest()==old['output_sha256'][f],'REFERENCE_OUTPUT_CORRUPT');a=out/run/f;row=compare_csv(a,exp);row.update(run=run,file=f,byte_identical=sha(a)==old['output_sha256'][f]);rows.append(row)
 receipt={'status':'PYARROW_PARITY_PASS' if reader=='pyarrow' else 'FALLBACK_REGRESSION_PASS','reader':reader,'engine_sha256':fingerprint(),'file_checks':rows,'files_passed':len(rows),'byte_identical':sum(x['byte_identical'] for x in rows)};dump(out/'parity_receipt.json',receipt);return receipt
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--source',required=True);a.add_argument('--v02',required=True);a.add_argument('--out',required=True);a.add_argument('--reader',choices=['pyarrow','flat-test'],default='pyarrow');x=a.parse_args();print(json.dumps(verify(x.source,x.v02,x.out,x.reader),indent=2))
