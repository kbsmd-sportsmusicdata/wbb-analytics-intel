import sys, pathlib, io, zipfile, json, datetime as dt
import pytest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'engine'))
from publication import validate_run,validate_binding,resolve
from parity import compare_csv
from runner import Blocked
REPO='owner/repo'; RUN=123; HEAD='a'*40; PUB='b'*40; H='c'*64
BASE={'id':RUN,'name':'ESPN Analytics WCBB — validated refresh','path':'.github/workflows/refresh_wcbb.yml','status':'completed','conclusion':'success','head_branch':'main','head_repository':{'full_name':REPO},'repository':{'full_name':REPO},'run_attempt':2,'head_sha':HEAD,'html_url':'https://github.com/owner/repo/actions/runs/123'}
BIND={'repository':REPO,'upstream_run_id':str(RUN),'upstream_run_attempt':2,'published':True,'publication_sha':PUB,'source_run_id':'20261128T003152Z','manifest_sha256':H}
def test_run_accepts_correct_run():validate_run(BASE,REPO,RUN)
@pytest.mark.parametrize('field,value',[('conclusion','failure'),('head_branch','dev'),('status','in_progress'),('name','Other'),('path','.github/workflows/other.yml'),('head_repository',{'full_name':'fork/repo'})])
def test_run_blocks_bad_metadata(field,value):
 with pytest.raises(Blocked):validate_run(dict(BASE,**{field:value}),REPO,RUN)
@pytest.mark.parametrize('field,value',[('upstream_run_attempt',1),('published',False),('publication_sha','main'),('manifest_sha256','bad'),('repository','fork/repo')])
def test_binding_blocks_mismatch(field,value):
 with pytest.raises(Blocked):validate_binding(dict(BIND,**{field:value}),BASE,REPO)
def test_bound_artifact(monkeypatch):
 buf=io.BytesIO()
 with zipfile.ZipFile(buf,'w') as z:z.writestr('publication.json',json.dumps(BIND))
 def api(repo,path,token):
  if path==f'actions/runs/{RUN}':return json.dumps(BASE).encode()
  if 'artifacts?per_page' in path:return json.dumps({'total_count':1,'artifacts':[{'id':9,'name':'wbb-publication-binding-2','expired':False,'size_in_bytes':1000}]}).encode()
  if path=='actions/artifacts/9/zip':return buf.getvalue()
  if path=='commits/'+PUB:return json.dumps({'sha':PUB,'commit':{'message':'data(wcbb): publish validated ESPN snapshot'},'parents':[{'sha':HEAD}]}).encode()
  raise ValueError(path)
 monkeypatch.setattr('publication.api',api)
 assert resolve(REPO,RUN,'fake')['publication_sha']==PUB
 def missing(repo,path,token):
  if 'artifacts?per_page' in path:return b'{"total_count":0,"artifacts":[]}'
  return api(repo,path,token)
 monkeypatch.setattr('publication.api',missing)
 with pytest.raises(Blocked,match='PUBLICATION_BINDING_ARTIFACT_MISSING_OR_AMBIGUOUS'):resolve(REPO,RUN,'fake')
def test_parity_numeric_format(tmp_path):
 a=tmp_path/'a.csv';a.write_text('player_id,value,category\n01,1.0,x\n02,,y\n');assert compare_csv(a,b'player_id,value,category\n01,1,x\n02,,y\n')['semantic_match']
@pytest.mark.parametrize('expected',[b'player_id,value,category\n1,1,x\n02,,y\n',b'player_id,value,category\n01,2,x\n02,,y\n',b'player_id,value,category\n01,1,x\n02,0,y\n',b'player_id,value,category\n01,1,z\n02,,y\n'])
def test_parity_blocks_changed_values(tmp_path,expected):
 a=tmp_path/'a.csv';a.write_text('player_id,value,category\n01,1,x\n02,,y\n')
 with pytest.raises(Blocked):compare_csv(a,expected)
