"""Generalized immutable staging. Production defaults to PyArrow; flat reader only for fixture verification."""
from pathlib import Path
import argparse, datetime as dt, hashlib, io, json, os, re, subprocess, tempfile, zipfile, shutil, sys
import pandas as pd
import numpy as np
from native import validate, RULE_SHA, EXPECTED_MEMBER, CAUTIONS, FILES, KEY
ROOT=Path(__file__).resolve().parents[1]
VERSION='WBB_INTELLIGENCE_0.3_NATIVE'; CONTEXT='WBB_INTELLIGENCE_0.2_NATIVE'
BASE='data/processed/phase2/d1_population/'
class Blocked(RuntimeError): pass
def req(v,msg):
 if not bool(v): raise Blocked(msg)
def hash_bytes(v):return hashlib.sha256(v).hexdigest()
def sha(p):return hash_bytes(Path(p).read_bytes())
def load(p):return json.loads(Path(p).read_text())
def dump(p,o):Path(p).write_text(json.dumps(o,sort_keys=True,indent=2,allow_nan=False)+'\n')
def time_of(s):return dt.datetime.strptime(s,'%Y%m%dT%H%M%SZ').replace(tzinfo=dt.timezone.utc)
def check_fresh(run,now,max_hours=8):
 age=(now-time_of(run)).total_seconds()/3600;req(-5/60<=age<=max_hours,'STALE_OR_FUTURE_SOURCE')
def git(repo,*args):return subprocess.check_output(['git','-C',str(repo),*args],text=True).strip()
def context():
 m=load(ROOT/'config/context_manifest.json')
 for name,h in m.items():req(sha(ROOT/name)==h,'CONTEXT_HASH_MISMATCH '+name)
 return m
def fingerprint():
 names=['engine/native.py','engine/runner.py','engine/state.py','engine/compare.py','engine/publication.py','engine/ci_promote.py','engine/parity.py','engine/intelligence.py','engine/operational_receipt.py','engine/readout.py','engine/fixture_feed_audit.py','config/intelligence_policy.json','config/schema_contract.json','config/context_manifest.json','requirements.txt']
 return hash_bytes(json.dumps({n:sha(ROOT/n) for n in names},sort_keys=True).encode())
def release_id(run,engine_sha):
 return run+'__'+VERSION.replace('.','_')+'__'+engine_sha[:16]
class Source:
 def __init__(self,*,repo=None,archive=None,fixture_run=None,commit=None):
  self.repo=Path(repo).resolve() if repo else None; self.archive=Path(archive).resolve() if archive else None;self.fixture_run=fixture_run;self.commit=commit;self.z=None
  req(bool(repo)^bool(archive),'SELECT_ONE_SOURCE')
  if self.repo:
   req(not fixture_run,'FIXTURE_RUN_ONLY_FOR_ARCHIVE');req(re.fullmatch('[a-f0-9]{40}',commit or ''),'PINNED_SHA_REQUIRED');req(git(self.repo,'rev-parse','HEAD')==commit,'CHECKOUT_SHA_MISMATCH');req(not git(self.repo,'status','--porcelain'),'DIRTY_SOURCE_CHECKOUT')
  else:
   self.z=zipfile.ZipFile(archive); roots={n.split('/')[0] for n in self.z.namelist()};req(len(roots)==1,'ARCHIVE_ROOT');self.prefix=roots.pop()+'/'
   req(not fixture_run or re.fullmatch(r'\d{8}T\d{6}Z',fixture_run),'INVALID_FIXTURE_RUN')
 def get(self,n):
  if self.z:return self.z.read(self.prefix+n)
  p=self.repo/n;req(p.resolve().is_relative_to(self.repo) and not p.is_symlink(),'UNSAFE_SOURCE_PATH');return p.read_bytes()
 def json(self,n):return json.loads(self.get(n))
 def manifests(self):
  base=f'data/processed/snapshots/{self.fixture_run}/phase2/d1_population/' if self.fixture_run else BASE
  mb=self.get(base+'manifest.json');m=json.loads(mb);run=m['source_run_id'];time_of(run)
  req(not self.fixture_run or self.fixture_run==run,'FIXTURE_RUN_MISMATCH')
  pm=self.json(f'data/processed/snapshots/{run}/manifest.json' if self.fixture_run else 'data/processed/manifest.json')
  if self.fixture_run:
   bm={'source_run_id':run,'seasons':{'2026':self.json(f'data/benchmarks/current/{run}/manifest.json'),'2025':self.json(f"data/benchmarks/historical/{m['source_reference_ids']['2025']}/manifest.json")}}
  else:bm=self.json('data/benchmarks/latest/manifest.json')
  req(pm['source_run_id']==bm['source_run_id']==run,'CROSS_MANIFEST_VINTAGE_MISMATCH');req(pm['status'] in ('PASS','PASS_WITH_REVIEW') and m['status'] in ('PASS','PASS_WITH_REVIEW'),'UPSTREAM_NOT_ACCEPTED');req(m['version']=='phase2_v2_d1' and m['reference_matches_cohort'] is True,'POPULATION_CONTRACT_DRIFT');req(m['config_sha256']==RULE_SHA and m['membership_input_sha256']==EXPECTED_MEMBER,'CONFIG_OR_MEMBERSHIP_DRIFT');req(set(m['cautions'])<=set(CAUTIONS),'UNREVIEWED_CAUTION');req(set(m['seasons'])=={'2025','2026'},'SEASON_ROLLOVER_REQUIRES_REVIEW');return base,mb,m,bm
 def close(self):
  if self.z:self.z.close()
def read_parquet(raw,expected,reader):
 req(raw[:4]==raw[-4:]==b'PAR1','INVALID_PARQUET_MAGIC')
 if reader=='flat-test':
  from flat_reader import read,metadata
  schema=[(x[4].decode(),x.get(1),x.get(3),x.get(6)) for x in metadata(raw)[2]];req([list(x) for x in schema]==expected,'PHYSICAL_SCHEMA_DRIFT');return read(raw)
 import pyarrow as pa, pyarrow.parquet as pq
 pf=pq.ParquetFile(pa.BufferReader(raw));sc=pf.schema
 # Map pinned flat Parquet thrift physical/converted types to Arrow-visible metadata.
 phy={0:'BOOLEAN',1:'INT32',2:'INT64',3:'INT96',4:'FLOAT',5:'DOUBLE',6:'BYTE_ARRAY',7:'FIXED_LEN_BYTE_ARRAY'}
 conv={0:'UTF8',18:'INT_64',17:'INT_32',13:'UINT_64',12:'UINT_32'}
 fields=expected[1:];req(len(sc)==len(fields),'SCHEMA_COLUMN_COUNT_DRIFT')
 for i,(name,ptype,rep,converted) in enumerate(fields):
  c=sc.column(i);req(c.name==name and c.path==name and c.physical_type==phy[ptype] and c.max_repetition_level==0 and c.max_definition_level==(1 if rep==1 else 0),'PHYSICAL_SCHEMA_DRIFT '+name)
  req(converted is None and c.converted_type=='NONE' or converted in conv and c.converted_type==conv[converted],'LOGICAL_SCHEMA_DRIFT '+name)
 table=pf.read();req(table.num_rows==pf.metadata.num_rows,'FOOTER_ROW_COUNT_MISMATCH');return table.to_pandas()
def stage(src,out,*,reader='pyarrow',now=None,binding=None):
 req(not sys.flags.optimize,'ASSERTIONS_MUST_BE_ENABLED');req(reader in ('pyarrow','flat-test'),'UNSUPPORTED_READER');fixture=src.archive is not None;req(fixture or reader=='pyarrow','PRODUCTION_REQUIRES_PYARROW');req(fixture or binding,'PUBLICATION_BINDING_REQUIRED');out=Path(out).resolve();req(not out.exists(),'STAGING_ALREADY_EXISTS');req(not src.repo or not out.is_relative_to(src.repo),'OUTPUT_INSIDE_SOURCE')
 cm=context();schema=load(ROOT/'config/schema_contract.json');base,mb,m,bm=src.manifests();run=m['source_run_id']
 if not fixture:
  check_fresh(run,now or dt.datetime.now(dt.timezone.utc));req(binding['publication_sha']==src.commit and binding['source_run_id']==run and binding['manifest_sha256']==hash_bytes(mb),'PUBLICATION_BINDING_MISMATCH');req(binding.get('upstream_conclusion')=='success','UPSTREAM_NOT_SUCCESSFUL')
 rules_bytes=src.get('data/reference/peer_benchmark_rules_v2.json');req(hash_bytes(rules_bytes)==RULE_SHA,'RULE_BYTES_MISMATCH');rules=json.loads(rules_bytes)
 for k,h in EXPECTED_MEMBER.items():req(hash_bytes(src.get(k))==h,'MEMBERSHIP_BYTES_MISMATCH '+k)
 out.parent.mkdir(parents=True,exist_ok=True);tmp=Path(tempfile.mkdtemp(prefix='.stage-',dir=out.parent));inputs={};seasons=[]
 try:
  (tmp/'source_manifest.json').write_bytes(mb)
  for y in sorted(map(int,m['seasons'])):
   frames=[]
   for f in FILES:
    k=f'season={y}/{f}.parquet';raw=src.get(base+k);h=hash_bytes(raw);req(h==m['output_sha256'][k],'INPUT_HASH_MISMATCH '+k);inputs[k]=h
    if not src.fixture_run:req(hash_bytes(src.get(f'data/processed/snapshots/{run}/phase2/d1_population/'+k))==h,'FROZEN_CURRENT_COPY_MISMATCH '+k)
    frames.append(read_parquet(raw,schema[f'{y}/{f}'],reader))
   p,s,r=frames;ct=m['seasons'][str(y)];req(len(p)==ct['d1_player_rows'] and len(s)==ct['d1_skill_rows'] and int(p.d1_benchmark_eligible.sum())==ct['d1_eligible_players'],'MANIFEST_ROW_COUNTS');req(bm['seasons'][str(y)]['reference_id']==m['source_reference_ids'][str(y)] and p.retrieval_utc.eq(bm['seasons'][str(y)]['retrieved_utc']).all(),'BENCHMARK_VINTAGE_MISMATCH')
   o,t,rec=validate(p,s,r,y,run,m['source_reference_ids'][str(y)],rules);dd=tmp/f'season={y}';dd.mkdir();o.to_csv(dd/'enhanced_players.csv',index=False);t.to_csv(dd/'film_review_topics.csv',index=False);rec.to_csv(dd/'reference_verification.csv',index=False);seasons.append(dict(api_season=y,players=len(o),eligible=int(o.wx_native_exposure_eligible.sum()),skills=len(s),references=len(rec),valid_references=int(rec.valid.sum()),film_topic_records=len(t),film_topic_players=int(t.player_id.nunique()),retrieval_utc=p.retrieval_utc.iloc[0]));print('VALIDATED',run,y,flush=True)
  req(sum(x['references'] for x in seasons)==m['reference_rows'],'REFERENCE_TOTAL_MISMATCH');eng=fingerprint();rid=release_id(run,eng)
  receipt=dict(status='TEST_ONLY_PASS' if fixture else 'STAGED_PROVISIONAL',source_run_id=run,release_id=rid,source_commit=src.commit,publication_binding=binding,context_version=CONTEXT,engine_version=VERSION,engine_sha256=eng,context_sha256=cm,source_manifest_sha256=hash_bytes(mb),source_input_sha256=inputs,seasons=seasons,reader=reader,scope='NATIVE_PROVISIONAL_ONLY',production_authorized=False,combined_denominator_authorized=False,output_sha256={str(p.relative_to(tmp)):sha(p) for p in sorted(tmp.rglob('*')) if p.is_file()});dump(tmp/'receipt.json',receipt);os.rename(tmp,out);return receipt
 finally:
  if tmp.exists():shutil.rmtree(tmp)
def main():
 p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--repo');g.add_argument('--archive');p.add_argument('--commit');p.add_argument('--fixture-run');p.add_argument('--binding');p.add_argument('--reader',choices=['pyarrow','flat-test'],default='pyarrow');p.add_argument('--out',required=True);a=p.parse_args();src=None
 try:
  src=Source(repo=a.repo,archive=a.archive,fixture_run=a.fixture_run,commit=a.commit);r=stage(src,a.out,reader=a.reader,binding=load(a.binding) if a.binding else None);print(json.dumps(r,indent=2));return 0
 except Exception as e:print(json.dumps({'status':'BLOCKED','reason':str(e) or type(e).__name__}),file=sys.stderr);return 2
 finally:
  if src:src.close()
if __name__=='__main__':sys.exit(main())
