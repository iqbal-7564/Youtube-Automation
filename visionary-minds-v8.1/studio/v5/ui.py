"""Local dashboard with durable jobs, explicit identity review and provenance."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import json,threading,secrets,re
from .evidence import report_status
from .spec import validate,from_script,from_llm
from .pipeline import render,prepare_presenter,needs
from .engines import Engines
from .jobs import JobStore,BusyError,DashboardLock
from studio.core import sha

def serve(cfg,port):
    if not 1024<=port<=65535:raise ValueError("Port must be 1024–65535")
    root=Path.cwd().resolve();output=root/"output"/"v8"
    with DashboardLock(output/"studio.lock"):
        _serve(cfg,port,root,output)

def _serve(cfg,port,root,output):
    token=secrets.token_urlsafe(24);host=f"127.0.0.1:{port}";store=JobStore(output/"jobs.sqlite3")
    page=Path(__file__).with_name("ui.html").read_text(encoding="utf-8").replace("__SESSION__",token)
    def work(job,payload,kind):
        key=job["id"]
        try:
            progress=lambda msg:store.update(key,progress=msg)
            if kind=="plan":
                if payload.get("script","").strip():p=from_script(payload["title"],payload["style"],payload["format"],payload["script"],payload["mode"],payload.get("portrait",""),payload.get("rights",""))
                else:p=from_llm(payload["title"],payload["style"],payload["format"],payload.get("brief",""),cfg,payload["mode"])
                p["background_policy"]=payload.get("backgroundPolicy","catalog");p=validate(p)
                if payload.get("assetCatalog","").strip():
                    if payload["mode"]!="adaptive":raise ValueError("Asset catalog requires adaptive mode")
                    from .catalog import select_assets
                    p=select_assets(p,payload["assetCatalog"])
                result={"plan":p}
            elif kind=="prepare":
                p=validate(payload["plan"])
                if not any(s["route"]=="presenter" for s in p["shots"]):raise ValueError("Storyboard has no presenter shots")
                out=output/key/"identity";out.mkdir(parents=True)
                portrait,driver,info=prepare_presenter(p,root,out,cfg,Engines(cfg,progress),True)
                if driver:raise ValueError("Driving-video review is available in CLI; use a portrait for this dashboard")
                candidate=out/"presenter.png" if (out/"presenter.png").is_file() else Path(p["presenter"]["portrait"]).expanduser()
                if not candidate.is_absolute():candidate=root/candidate
                p["presenter"]["portrait"]=str(candidate.resolve())
                p["presenter"]["approved_sha256"]=""
                if not p["presenter"]["rights"]:p["presenter"]["rights"]="Fictional synthetic adult portrait generated locally for this project"
                result={"plan":p,"identity_hash":sha(candidate),"portrait":"/artifact/"+key+"/portrait","identity":info}
            else:
                p=validate(payload["plan"]);dest=output/key/"video.mp4";dest.parent.mkdir(parents=True)
                report=render(p,root,dest,cfg,payload.get("audio") or None,bool(payload.get("estimated")),bool(payload.get("preview")),True,progress)
                result={"video":"/artifact/"+key+"/video","report":report,"subtitles":"/artifact/"+key+"/subtitles","report_url":"/artifact/"+key+"/report"}
            store.update(key,state="done",**result)
        except Exception as e:store.update(key,state="failed",error=f"{type(e).__name__}: {e}")
    class Handler(BaseHTTPRequestHandler):
        def reply(self,code,body,mime="application/json"):
            if not isinstance(body,bytes):body=json.dumps(body).encode()
            self.send_response(code);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(body)));self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.send_header("Referrer-Policy","no-referrer");self.end_headers()
            try:self.wfile.write(body)
            except (BrokenPipeError,ConnectionResetError):pass
        def valid(self):return self.headers.get("Host")==host
        def do_GET(self):
            if not self.valid():return self.reply(403,{"error":"Local host only"})
            path=urlsplit(self.path).path
            if path=="/":return self.reply(200,page.encode(),"text/html; charset=utf-8")
            if path=="/doctor":return self.reply(200,report_status(cfg,root))
            if path=="/jobs":return self.reply(200,store.list(30))
            if path=="/sample":
                sample=root/"examples"/"cinematic-camera"/"plan.json"
                if not sample.is_file():sample=root/"examples"/"adaptive-camera.json"
                p=json.loads(sample.read_text())
                for shot in p["shots"]:
                    for key in ("asset","background"):
                        if shot.get(key):shot[key]=str((sample.parent/shot[key]).resolve())
                return self.reply(200,p)
            if re.fullmatch(r"/status/[a-f0-9]{32}",path):
                j=store.get(path.split("/")[-1]);return self.reply(200,j) if j else self.reply(404,{"error":"Unknown job"})
            match=re.fullmatch(r"/artifact/([a-f0-9]{32})/(video|subtitles|report|portrait)",path)
            if match:
                key,kind=match.groups();j=store.get(key)
                if not j or j["state"]!="done":return self.reply(404,{"error":"Unknown artifact"})
                names={"video":("video.mp4","video/mp4"),"subtitles":("video.srt","text/plain"),"report":("video.report.json","application/json"),"portrait":("identity/presenter-reference.png","image/png")}
                name,mime=names[kind];f=output/key/name
                if not f.is_file() or f.stat().st_size==0:return self.reply(404,{"error":"Artifact missing"})
                size=f.stat().st_size;start=0;end=size-1;partial=False
                if self.headers.get("Range"):
                    r=re.fullmatch(r"bytes=(\d+)-(\d*)",self.headers["Range"])
                    if not r:return self.reply(416,{"error":"Unsupported Range"})
                    start=int(r.group(1));end=min(end,int(r.group(2))) if r.group(2) else end;partial=True
                    if start>end:return self.reply(416,{"error":"Invalid Range"})
                self.send_response(206 if partial else 200);self.send_header("Content-Type",mime);self.send_header("Accept-Ranges","bytes");self.send_header("Content-Length",str(end-start+1));self.send_header("X-Content-Type-Options","nosniff")
                if partial:self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
                self.end_headers()
                try:
                    with f.open("rb") as fp:
                        fp.seek(start);remaining=end-start+1
                        while remaining:
                            chunk=fp.read(min(1024*1024,remaining))
                            if not chunk:break
                            self.wfile.write(chunk);remaining-=len(chunk)
                except (BrokenPipeError,ConnectionResetError):pass
                return
            return self.reply(404,{"error":"Not found"})
        def do_POST(self):
            if not self.valid() or self.headers.get("X-V5-Session")!=token:return self.reply(403,{"error":"Invalid local session"})
            path=urlsplit(self.path).path
            if path not in ("/plan","/render","/prepare","/check"):return self.reply(404,{"error":"Not found"})
            try:
                n=int(self.headers.get("Content-Length",0))
                if not 1<=n<=2_000_000:raise ValueError("Invalid request size")
                payload=json.loads(self.rfile.read(n))
                if not isinstance(payload,dict):raise ValueError("Expected object")
                if path!="/plan":
                    p=validate(payload["plan"]);title=p["title"]
                    if path=="/check":
                        required=needs(p,cfg,bool(payload.get("audio")),bool(payload.get("estimated")))
                        status=report_status(cfg,root)
                        return self.reply(200,{"required":required,"missing":[k for k in required if not status[k]["ready"]],"states":{k:status[k]["state"] for k in required}})
                else:title=str(payload.get("title",""))
            except (ValueError,KeyError,TypeError) as e:return self.reply(400,{"error":str(e)})
            try:job=store.create(path[1:],title)
            except BusyError as e:return self.reply(409,{"error":str(e)})
            threading.Thread(target=work,args=(job,payload,path[1:]),daemon=True).start();self.reply(202,{"id":job["id"]})
    s=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    print(f"V6 local browser studio: http://{host}",flush=True)
    try:s.serve_forever()
    except KeyboardInterrupt:pass
    finally:s.server_close()
