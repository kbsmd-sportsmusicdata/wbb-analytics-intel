"""Resolve publication via a run-bound upstream artifact or explicit reviewed manual mapping.
Never infer publication SHA from moving main or workflow_run.head_sha.
"""
import argparse,hashlib,io,json,os,re,urllib.request,zipfile
from pathlib import Path
from runner import req,dump,time_of
WORKFLOW='ESPN Analytics WCBB — validated refresh'; WORKFLOW_PATH='.github/workflows/refresh_wcbb.yml'; ARTIFACT='wbb-publication-binding'
class SafeRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):
  from urllib.parse import urlsplit
  if urlsplit(newurl).scheme!='https': raise ValueError('INSECURE_REDIRECT')
  nxt=super().redirect_request(req,fp,code,msg,headers,newurl)
  if nxt and urlsplit(newurl).netloc!=urlsplit(req.full_url).netloc:
   nxt.remove_header('Authorization');nxt.remove_header('authorization')
  return nxt
def api(repo,path,token):
 request=urllib.request.Request('https://api.github.com/repos/'+repo+'/'+path,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'wbb-intelligence-v03'});
 with urllib.request.build_opener(SafeRedirect()).open(request,timeout=30) as r:return r.read()
def validate_run(run,repo,run_id):
 req(str(run['id'])==str(run_id) and run['name']==WORKFLOW and run['path'].split('@')[0]==WORKFLOW_PATH,'UNEXPECTED_UPSTREAM_WORKFLOW');req(run['status']=='completed' and run['conclusion']=='success' and run['head_branch']=='main','UPSTREAM_NOT_SUCCESSFUL_MAIN');req(run['head_repository']['full_name'].lower()==repo.lower() and run['repository']['full_name'].lower()==repo.lower(),'UPSTREAM_REPO_MISMATCH')
def validate_binding(b,run,repo):
 req(b['repository'].lower()==repo.lower() and str(b['upstream_run_id'])==str(run['id']) and int(b['upstream_run_attempt'])==int(run['run_attempt']),'RUN_BINDING_MISMATCH');req(b['published'] is True,'NO_NEW_PUBLICATION');req(re.fullmatch('[0-9a-f]{40}',b['publication_sha']) and re.fullmatch('[0-9a-f]{64}',b['manifest_sha256']),'INVALID_BINDING_HASH');time_of(b['source_run_id']);return dict(b,upstream_conclusion='success',upstream_head_sha=run['head_sha'],upstream_run_url=run['html_url'])
def resolve(repo,run_id,token,manual=None):
 req(re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo) and str(run_id).isdigit(),'INVALID_REPO_OR_RUN');run=json.loads(api(repo,f'actions/runs/{run_id}',token));validate_run(run,repo,run_id)
 if manual:
  b=dict(manual,repository=repo,upstream_run_id=run_id,upstream_run_attempt=run['run_attempt'],published=True,binding_type='REVIEWED_MANUAL_MAPPING');req(b.pop('review_attestation',False) is True,'MANUAL_MAPPING_NOT_ATTESTED')
 else:
  # Only the current attempt's artifact name; ambiguity/expiration blocks.
  expected=f'{ARTIFACT}-{run["run_attempt"]}';items=json.loads(api(repo,f'actions/runs/{run_id}/artifacts?per_page=100',token));req(items['total_count']<=100,'ARTIFACT_LIST_TRUNCATED');matches=[a for a in items['artifacts'] if a['name']==expected and not a['expired']];req(len(matches)==1,'PUBLICATION_BINDING_ARTIFACT_MISSING_OR_AMBIGUOUS');a=matches[0];req(a['size_in_bytes']<65536,'PUBLICATION_BINDING_ARTIFACT_TOO_LARGE');raw=api(repo,f'actions/artifacts/{a["id"]}/zip',token)
  with zipfile.ZipFile(io.BytesIO(raw)) as z:
   req(z.namelist()==['publication.json'] and z.getinfo('publication.json').file_size<32768,'INVALID_BINDING_ARTIFACT');b=json.loads(z.read('publication.json'))
  b['binding_type']='UPSTREAM_RUN_ARTIFACT';b['artifact_id']=a['id']
 b=validate_binding(b,run,repo)
 commit=json.loads(api(repo,'commits/'+b['publication_sha'],token));req(commit['sha']==b['publication_sha'],'PUBLICATION_COMMIT_MISMATCH');req(commit['commit']['message'].startswith('data(wcbb): publish validated ESPN snapshot'),'UNEXPECTED_PUBLICATION_COMMIT');req(any(x['sha']==run['head_sha'] for x in commit['parents']),'PUBLICATION_NOT_DIRECT_CHILD_OF_RUN_HEAD');return b
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--repo',required=True);p.add_argument('--run-id',required=True);p.add_argument('--out',required=True);p.add_argument('--manual-sha');p.add_argument('--manual-run');p.add_argument('--manual-manifest');p.add_argument('--attest',action='store_true');a=p.parse_args();manual={'publication_sha':a.manual_sha,'source_run_id':a.manual_run,'manifest_sha256':a.manual_manifest,'review_attestation':a.attest} if a.manual_sha else None;dump(Path(a.out),resolve(a.repo,a.run_id,os.environ['GH_TOKEN'],manual))
