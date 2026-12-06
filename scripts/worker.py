#!/usr/bin/env python3
import json,os,pathlib,shutil,subprocess,sys,time,urllib.error,urllib.parse,urllib.request
from datetime import datetime,timezone
API="https://api.github.com"; REPO=os.environ["GITHUB_REPOSITORY"]; TOKEN=os.environ["GITHUB_TOKEN"]
RUN_ID=int(os.environ["GITHUB_RUN_ID"]); RUN_URL=f"https://github.com/{REPO}/actions/runs/{RUN_ID}"
BLENDER=os.environ["BLENDER_BIN"]; ROOT=pathlib.Path(os.environ.get("GITHUB_WORKSPACE",".")); OUT=ROOT/"worker-output"; RESULTS=OUT/"results"
def now(): return datetime.now(timezone.utc).isoformat()
def api(method,path,payload=None):
 d=None if payload is None else json.dumps(payload).encode(); r=urllib.request.Request(API+path,data=d,method=method)
 r.add_header("Authorization",f"Bearer {TOKEN}"); r.add_header("Accept","application/vnd.github+json"); r.add_header("X-GitHub-Api-Version","2022-11-28")
 if d is not None:r.add_header("Content-Type","application/json")
 try:
  with urllib.request.urlopen(r,timeout=30) as x:
   b=x.read(); return json.loads(b) if b else None
 except urllib.error.HTTPError as e: raise RuntimeError(f"GitHub API HTTP {e.code}: {e.read().decode('utf-8','replace')}") from e
def ensure_labels():
 have={x["name"] for x in api("GET",f"/repos/{REPO}/labels?per_page=100")}
 for n,c in [("cf-queued","1d76db"),("cf-running","fbca04"),("cf-completed","0e8a16"),("cf-failed","b60205")]:
  if n not in have:
   try:api("POST",f"/repos/{REPO}/labels",{"name":n,"color":c})
   except RuntimeError as e:
    if "422" not in str(e):raise
def comment(n,s):api("POST",f"/repos/{REPO}/issues/{n}/comments",{"body":s})
def update(n,labels=None,state=None):
 d={}
 if labels is not None:d["labels"]=labels
 if state is not None:d["state"]=state
 api("PATCH",f"/repos/{REPO}/issues/{n}",d)
def download(url,path):
 if urllib.parse.urlparse(url).scheme!="https":raise ValueError("input_url must use HTTPS")
 req=urllib.request.Request(url,headers={"User-Agent":"CharacterFoundry/1.0"}); total=0
 with urllib.request.urlopen(req,timeout=60) as r,path.open("wb") as out:
  if r.headers.get("Content-Length") and int(r.headers["Content-Length"])>100*1024*1024:raise ValueError("Input exceeds 100 MiB")
  while True:
   b=r.read(1024*1024)
   if not b:break
   total+=len(b)
   if total>100*1024*1024:raise ValueError("Input exceeds 100 MiB")
   out.write(b)
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):return None
def download_artifact(artifact_id,path):
 if not str(artifact_id).isdigit():raise ValueError("input_artifact_id must be an integer")
 # Use GitHub CLI for artifact transfer: it handles GitHub's short-lived
 # artifact redirect/SAS flow without leaking the API Authorization header.
 meta=api("GET",f"/repos/{REPO}/actions/artifacts/{int(artifact_id)}")
 run_id=int(meta["workflow_run"]["id"])
 artifact_name=meta.get("name")
 if not artifact_name:raise RuntimeError(f"Artifact {artifact_id} has no name")
 target=path.parent/"source-artifact"
 target.mkdir(parents=True,exist_ok=True)
 env=os.environ.copy(); env["GH_TOKEN"]=TOKEN
 command=["gh","run","download",str(run_id),"--repo",REPO,"--name",artifact_name,"--dir",str(target)]
 p=subprocess.run(command,cwd=ROOT,env=env,capture_output=True,text=True,timeout=180)
 if p.returncode:raise RuntimeError(f"gh run download failed ({p.returncode}): {(p.stderr or p.stdout)[-2000:]}")
 matches=list(target.rglob("candidate.glb"))
 if len(matches)!=1:raise RuntimeError(f"Expected one candidate.glb in downloaded A artifact, found {len(matches)}")
 if matches[0].stat().st_size>100*1024*1024:raise ValueError("Input artifact exceeds 100 MiB")
 shutil.copyfile(matches[0],path)
 shutil.rmtree(target,ignore_errors=True)
def execute(req,folder):
 op=req.get("operation")
 if op=="blender_info":
  expr="import bpy,json; print('CF_INFO='+json.dumps({'version':bpy.app.version_string,'version_tuple':list(bpy.app.version),'background':bpy.app.background}))"
  p=subprocess.run([BLENDER,"--background","--factory-startup","--python-expr",expr],cwd=ROOT,capture_output=True,text=True,timeout=180)
  (folder/"blender.log").write_text(p.stdout+"\n--- STDERR ---\n"+p.stderr)
  if p.returncode:raise RuntimeError(f"Blender probe exit {p.returncode}")
  marker=next((s for s in p.stdout.splitlines() if s.startswith("CF_INFO=")),None)
  if not marker:raise RuntimeError("Blender probe marker missing")
  return json.loads(marker.split("=",1)[1])
 if op=="rig_layout_rebuild":
  if not req.get("input_url") and not req.get("input_artifact_id"):raise ValueError("rig_layout_rebuild requires input_url or input_artifact_id")
  src=folder/"input.glb"; dst=folder/"candidate.glb"; report=folder/"rig_layout.json"
  if req.get("input_artifact_id"):download_artifact(req["input_artifact_id"],src)
  else:
   downloaded=folder/"input-download"
   download(req["input_url"],downloaded)
   # Release assets are per-request ZIPs containing candidate.glb; accept
   # either a direct GLB URL or the exact result.zip URL.
   import zipfile
   if zipfile.is_zipfile(downloaded):
    import zipfile
    with zipfile.ZipFile(downloaded) as archive:
     matches=[n for n in archive.namelist() if n.endswith("candidate.glb")]
     if len(matches)!=1:raise RuntimeError(f"Expected one candidate.glb in input release ZIP, found {len(matches)}")
     src.write_bytes(archive.read(matches[0]))
   else:
    shutil.copyfile(downloaded,src)
  p=subprocess.run([BLENDER,"--background","--factory-startup","--python",str(ROOT/"scripts/rig_layout.py"),"--",str(src),str(dst),str(report)],cwd=ROOT,capture_output=True,text=True,timeout=1800)
  (folder/"blender.log").write_text(p.stdout+"\\n--- STDERR ---\\n"+p.stderr)
  if p.returncode or not dst.exists() or not report.exists():raise RuntimeError(f"Rig layout rebuild exit {p.returncode}")
  return json.loads(report.read_text())
 if op=="rig_step":
  artifact_id=req.get("input_artifact_id")
  if not req.get("input_url") and not artifact_id:raise ValueError("rig_step requires input_url or input_artifact_id")
  bone=req.get("parameters",{}).get("bone")
  if not isinstance(bone,dict):raise ValueError("rig_step requires parameters.bone")
  src=folder/"input.glb"; dst=folder/"candidate.glb"; report=folder/"rig_step.json"; params=folder/"bone_params.json"
  if artifact_id:
   # download_artifact extracts the Actions archive and copies candidate.glb
   # directly to the requested path; it does not return a ZIP archive.
   download_artifact(artifact_id,src)
  else:download(req["input_url"],src)
  params.write_text(json.dumps({"bone":bone},ensure_ascii=False))
  env=os.environ.copy(); env["CF_BONE_PARAMS"]=str(params)
  p=subprocess.run([BLENDER,"--background","--factory-startup","--python",str(ROOT/"scripts/rig_step.py"),"--",str(src),str(dst),str(report)],cwd=ROOT,env=env,capture_output=True,text=True,timeout=1800)
  (folder/"blender.log").write_text(p.stdout+"\n--- STDERR ---\n"+p.stderr)
  if p.returncode or not dst.exists() or not report.exists():raise RuntimeError(f"Rig step exit {p.returncode}")
  return json.loads(report.read_text())
 if op=="inspect_glb":
  if not req.get("input_url"):raise ValueError("inspect_glb requires input_url")
  src,report=folder/"input.glb",folder/"glb_inspection.json"; download(req["input_url"],src)
  p=subprocess.run([BLENDER,"--background","--factory-startup","--python",str(ROOT/"scripts/inspect_glb.py"),"--",str(src),str(report)],cwd=ROOT,capture_output=True,text=True,timeout=900)
  (folder/"blender.log").write_text(p.stdout+"\n--- STDERR ---\n"+p.stderr)
  if p.returncode or not report.exists():raise RuntimeError(f"GLB inspection exit {p.returncode}")
  return json.loads(report.read_text())
 raise ValueError(f"Unsupported operation: {op!r}")
def process(issue):
 n=int(issue["number"]); folder=RESULTS/str(n); folder.mkdir(parents=True,exist_ok=True); req={}; started=now()
 try:
  req=json.loads(issue.get("body") or "{}"); (folder/"request.json").write_text(json.dumps(req,indent=2))
  update(n,labels=["cf-running"]); comment(n,f"CF_CLAIMED worker_run_id={RUN_ID} worker_url={RUN_URL}")
  summary=execute(req,folder); status,error="completed",None
 except Exception as e:
  summary=None; status="failed"; error=f"{type(e).__name__}: {e}"; (folder/"error.txt").write_text(error)
 result={"schema_version":1,"issue_number":n,"job_id":req.get("job_id"),"operation":req.get("operation"),"status":status,"started_at":started,"finished_at":now(),"worker_run_id":RUN_ID,"worker_run_url":RUN_URL,"summary":summary,"error":error}
 (folder/"result.json").write_text(json.dumps(result,indent=2,ensure_ascii=False))
 # Publish a request-scoped ZIP as a GitHub Release asset. Unlike the
 # Actions artifact runtime service, the GitHub REST API is available to this
 # long-lived Python worker through GITHUB_TOKEN, so each request is public
 # immediately while A remains online and B can download by immutable tag.
 if status=="completed":
  try:
   import zipfile
   tag=f"cf-result-{n}-{RUN_ID}"
   archive=OUT/f"{tag}.zip"
   with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
    for item in folder.rglob("*"):
     if item.is_file(): z.write(item,item.relative_to(folder).as_posix())
   release=api("POST",f"/repos/{REPO}/releases",{"tag_name":tag,"name":f"Character Foundry result — issue {n}","body":f"Per-request result for {req.get('job_id')} from A run {RUN_ID}.","draft":False,"prerelease":True})
   upload_url=release["upload_url"].split("{",1)[0]+"?name=result.zip"
   upload_req=urllib.request.Request(upload_url,data=archive.read_bytes(),method="POST")
   upload_req.add_header("Authorization",f"Bearer {TOKEN}")
   upload_req.add_header("Accept","application/vnd.github+json")
   upload_req.add_header("Content-Type","application/zip")
   with urllib.request.urlopen(upload_req,timeout=300) as response: asset=json.loads(response.read().decode("utf-8"))
   result.update({"release_tag":tag,"release_id":release["id"],"asset_id":asset["id"],"download_url":asset["browser_download_url"],"archive_size":archive.stat().st_size})
  except Exception as e:
   status="failed"; result["status"]="failed"; result["error"]=f"release asset publish failed: {type(e).__name__}: {e}"
   (folder/"error.txt").write_text(result["error"])
 (folder/"result.json").write_text(json.dumps(result,indent=2,ensure_ascii=False))
 comment(n,"CF_RESULT "+json.dumps(result,ensure_ascii=False)); update(n,labels=["cf-completed" if status=="completed" else "cf-failed"],state="closed")
 print(f"[CF] issue={n} status={status}")
def refresh_code():
 # Refresh repository scripts between jobs without restarting the A session or
 # reinstalling Blender. If worker.py itself changed, exec a fresh interpreter
 # while preserving the same Actions run, Blender binary, and output directory.
 p=subprocess.run(["git","fetch","--quiet","origin","main"],cwd=ROOT,capture_output=True,text=True,timeout=60)
 if p.returncode:
  print(f"[CF] Code refresh skipped: {(p.stderr or p.stdout)[-1000:]}")
  return
 local=subprocess.run(["git","rev-parse","HEAD"],cwd=ROOT,capture_output=True,text=True,check=True).stdout.strip()
 remote=subprocess.run(["git","rev-parse","origin/main"],cwd=ROOT,capture_output=True,text=True,check=True).stdout.strip()
 if local==remote:return
 print(f"[CF] Updating worker code {local[:12]} -> {remote[:12]}")
 p=subprocess.run(["git","reset","--hard","origin/main"],cwd=ROOT,capture_output=True,text=True,timeout=60)
 if p.returncode:raise RuntimeError(f"Could not refresh worker code: {(p.stderr or p.stdout)[-1500:]}")
 os.execv(sys.executable,[sys.executable,str(ROOT/"scripts/worker.py")])
def main():
 minutes=max(1,min(int(os.getenv("SESSION_MINUTES","240")),300)); idle=max(30,min(int(os.getenv("IDLE_TIMEOUT_SECONDS","180")),1800))
 end=time.monotonic()+minutes*60; last=time.monotonic(); last_code_check=0
 RESULTS.mkdir(parents=True,exist_ok=True); OUT.mkdir(parents=True,exist_ok=True); ensure_labels()
 print(f"[CF] Worker online: run={RUN_ID}, max={minutes}m, idle={idle}s")
 while time.monotonic()<end:
  if time.monotonic()-last_code_check>=20:
   refresh_code(); last_code_check=time.monotonic()
  issues=api("GET",f"/repos/{REPO}/issues?state=open&labels=cf-queued&per_page=100&sort=created&direction=asc")
  queue=[]
  for item in issues:
   if "pull_request" in item: continue
   try: request=json.loads(item.get("body") or "{}")
   except (ValueError,TypeError): continue
   if str(request.get("target_worker_run_id",""))==str(RUN_ID): queue.append(item)
  if queue:
   # Refresh immediately before a job so rig_step.py always comes from main.
   refresh_code()
   for item in queue:
    if time.monotonic()>=end:break
    process(item); last=time.monotonic()
   continue
  if time.monotonic()-last>=idle:print("[CF] Idle timeout");break
  time.sleep(10)
 (OUT/"session_summary.json").write_text(json.dumps({"worker_run_id":RUN_ID,"worker_run_url":RUN_URL,"ended_at":now(),"result_issue_numbers":sorted(int(p.name) for p in RESULTS.iterdir() if p.is_dir())},indent=2))
if __name__=="__main__":main()
