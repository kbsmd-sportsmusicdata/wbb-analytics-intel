from pathlib import Path
import datetime as dt,json,sys,subprocess,shutil
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
from runner import dump,sha,Blocked,time_of,check_fresh,Source,read_parquet
from state import promote,rollback,pointer,verify_release
NOW=time_of('20261128T040000Z'); A='20261128T010000Z'; B='20261128T020000Z'; C='20261128T030000Z'
# Synthetic control fixtures, not real analytical releases. Tests exercise the state machine independently.
def fake(path,run,variant='',reader='pyarrow',context='x'):
 path.mkdir();inputs={f'season={y}/{f}.parquet':'a'*64 for y in (2025,2026) for f in ('player_peer_features','player_skill_peer_features','peer_benchmark_reference')};dump(path/'source_manifest.json',{'source_run_id':run,'output_sha256':inputs,'variant':variant}); mh=sha(path/'source_manifest.json');
 for y in (2025,2026):
  folder=path/f'season={y}';folder.mkdir()
  for f in ('enhanced_players','film_review_topics','reference_verification'):(folder/(f+'.csv')).write_text('key,value\n1,'+variant+'\n')
 r=dict(status='STAGED_PROVISIONAL',source_run_id=run,source_commit='b'*40,release_id=run+'__test',reader=reader,scope='NATIVE_PROVISIONAL_ONLY',production_authorized=False,combined_denominator_authorized=False,context_sha256={'ctx':context},engine_sha256='e'*64,source_manifest_sha256=mh,source_input_sha256=inputs,publication_binding={'source_run_id':run,'publication_sha':'b'*40,'manifest_sha256':mh,'upstream_conclusion':'success'},output_sha256={str(p.relative_to(path)):sha(p) for p in path.rglob('*') if p.is_file()});dump(path/'receipt.json',r);return path
def init(tmp):
 store=tmp/'store';a=fake(tmp/'a',A);promote(store,a,0,True,NOW);return store,a

def test_initialization(tmp_path):
 a=fake(tmp_path/'a',A);s=tmp_path/'store'
 with pytest.raises(Blocked,match='INITIALIZATION_REQUIRED'):promote(s,a,0,False,NOW)
 assert promote(s,a,0,True,NOW)['revision']==1
 assert pointer(s)['release_id']==A+'__test'

def test_generated_release_id_passes_state_verification(tmp_path):
 import runner
 a=fake(tmp_path/'generated',A)
 r=json.loads((a/'receipt.json').read_text())
 r['release_id']=runner.release_id(A,r['engine_sha256'])
 dump(a/'receipt.json',r)
 assert verify_release(a)[0]['release_id']==r['release_id']

def test_duplicate(tmp_path):
 s,a=init(tmp_path);assert promote(s,a,1,False,NOW)['status']=='NO_CHANGE';assert pointer(s)['revision']==1

def test_same_run_conflict(tmp_path):
 s,a=init(tmp_path);b=fake(tmp_path/'b',A,'changed');
 with pytest.raises(Blocked,match='SAME_RUN_CONFLICT'):promote(s,b,1,False,NOW)
 assert pointer(s)['revision']==1

def test_stale(tmp_path):
 a=fake(tmp_path/'a','20261126T010000Z');s=tmp_path/'store'
 with pytest.raises(Blocked,match='STALE_OR_FUTURE_SOURCE'):promote(s,a,0,True,NOW)
 assert pointer(s) is None

def test_future():
 with pytest.raises(Blocked,match='STALE_OR_FUTURE_SOURCE'):check_fresh('20261128T040601Z',NOW)

def test_revision_race(tmp_path):
 s,a=init(tmp_path);b=fake(tmp_path/'b',B);promote(s,b,1,False,NOW);c=fake(tmp_path/'c',C)
 with pytest.raises(Blocked,match='POINTER_CAS_CONFLICT'):promote(s,c,1,False,NOW)
 assert pointer(s)['revision']==2

def test_rollback_high_water(tmp_path):
 s,a=init(tmp_path);b=fake(tmp_path/'b',B);promote(s,b,1,False,NOW);r=rollback(s,A+'__test',2,'test recovery');assert r['high_water_run_id']==B and r['source_run_id']==A
 assert promote(s,b,3,False,NOW)['status']=='NO_CHANGE';assert pointer(s)['source_run_id']==A
 with pytest.raises(Blocked,match='SOURCE_REGRESSION'):promote(s,a,3,False,NOW)
 c=fake(tmp_path/'c',C);assert promote(s,c,3,False,NOW)['revision']==4

def test_corrupt_output(tmp_path):
 s,a=init(tmp_path);b=fake(tmp_path/'b',B);(b/'season=2026/enhanced_players.csv').write_text('corrupt')
 with pytest.raises(Blocked,match='OUTPUT_HASH_MISMATCH'):promote(s,b,1,False,NOW)
 assert pointer(s)['revision']==1

def test_corrupt_previous_pointer_target(tmp_path):
 s,a=init(tmp_path);(s/'releases'/f'{A}__test'/'season=2026/enhanced_players.csv').write_text('corrupt');b=fake(tmp_path/'b',B)
 with pytest.raises(Blocked,match='OUTPUT_HASH_MISMATCH'):promote(s,b,1,False,NOW)

def test_fixture_rejected(tmp_path):
 a=fake(tmp_path/'a',A,reader='flat-test')
 with pytest.raises(Blocked,match='NOT_PROMOTABLE'):promote(tmp_path/'store',a,0,True,NOW)

def test_context_change(tmp_path):
 s,a=init(tmp_path);b=fake(tmp_path/'b',B,context='new')
 with pytest.raises(Blocked,match='CONTEXT_CHANGE'):promote(s,b,1,False,NOW)

def test_recovery_orphan(tmp_path):
 s,a=init(tmp_path);b=fake(tmp_path/'b',B);shutil.copytree(b,s/'releases'/f'{B}__test');assert promote(s,b,1,False,NOW)['revision']==2

def test_bad_manifest_bytes():
 with pytest.raises(Blocked,match='INVALID_PARQUET_MAGIC'):read_parquet(b'junk',[],'flat-test')

def test_remote_cas(tmp_path):
 def g(p,*args,check=True):return subprocess.run(['git','-C',str(p),*args],check=check,capture_output=True,text=True)
 bare=tmp_path/'remote.git';bare.mkdir();g(bare,'init','--bare','--initial-branch=main');a=tmp_path/'clone1';b=tmp_path/'clone2';g(tmp_path,'clone',str(bare),str(a));g(a,'config','user.email','test@example.invalid');g(a,'config','user.name','Test');(a/'state').write_text('initial');g(a,'add','state');g(a,'commit','-m','initial');g(a,'push','origin','HEAD:main');g(tmp_path,'clone',str(bare),str(b));g(b,'config','user.email','test@example.invalid');g(b,'config','user.name','Test');
 for p,s in [(a,'first'),(b,'second')]: (p/'state').write_text(s);g(p,'commit','-am',s)
 assert g(a,'push','origin','HEAD:main').returncode==0;assert g(b,'push','origin','HEAD:main',check=False).returncode!=0
