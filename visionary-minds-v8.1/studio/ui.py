"""Loopback-only dashboard. No hosted web service, no third-party scripts."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import json,secrets,threading,time,uuid,webbrowser
from .core import *
from .editor import produce
from .models import plan_with_llm
from urllib.parse import urlsplit
ROOT=Path.cwd().resolve()
OUT=ROOT/"output"
TOKEN=secrets.token_urlsafe(24)
JOBS={}
LOCK=threading.Lock()
PAGE=Path(__file__).with_name("ui.html")
def serve(port):
    if not 1024<=port<=65535:raise ValueError("Use port 1024–65535")
    allowed=f"127.0.0.1:{port}"
    def config():
        path=ROOT/"config.json"
        return read_json(path) if path.is_file() else {}
    def work(job,command,payload):
        try:
            def progress(message):
                with LOCK:job["messages"].append(str(message))
            if command=="plan":
                if payload.get("script","").strip():
                    plan=make_manual(payload["title"],payload["style"],payload["format"],payload["script"],payload["visual"])
                else:plan=plan_with_llm(payload["title"],payload["style"],payload["format"],config(),payload.get("brief",""),payload["visual"])
                with LOCK:job.update(state="done",plan=plan)
            else:
                plan=validate(payload["plan"]);dest=OUT/job["id"]/"video.mp4";dest.parent.mkdir(parents=True)
                write_json(dest.parent/"plan.json",plan)
                result=produce(plan,ROOT,dest,config(),payload.get("voice","silent"),bool(payload.get("captions",True)),bool(payload.get("preview",True)),progress)
                with LOCK:job.update(state="done",video="/video/"+job["id"],result=result)
        except Exception as exc:
            with LOCK:job.update(state="failed",error=str(exc))
    class H(BaseHTTPRequestHandler):
        def reply(self,status,body,mime="application/json"):
            if not isinstance(body,bytes):body=json.dumps(body).encode()
            self.send_response(status);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(body)));self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.end_headers();self.wfile.write(body)
        def valid(self):return self.headers.get("Host")==allowed
        def do_GET(self):
            if not self.valid():return self.reply(403,{"error":"Loopback host required"})
            path=urlsplit(self.path).path
            if path=="/":
                self.reply(200,PAGE.read_text().replace("__TOKEN__",TOKEN).encode(),"text/html; charset=utf-8");return
            if path in ("/example/documentary","/example/product","/example/presenter"):
                name={"documentary":"quantum-mixed.json","product":"product.json","presenter":"talking-head.json"}[path.split("/")[-1]]
                p=read_json(ROOT/"examples"/name)
                for scene in p["scenes"]:
                    for field in ("asset","audio"):
                        if scene.get(field):scene[field]="examples/"+scene[field]
                return self.reply(200,p)
            if path.startswith("/status/"):
                key=path.split("/")[-1]
                with LOCK:
                    job=JOBS.get(key);data=json.loads(json.dumps(job)) if job else {"error":"Unknown job"}
                return self.reply(200 if job else 404,data)
            if path.startswith("/video/"):
                key=path.split("/")[-1]
                with LOCK:ok=key in JOBS and JOBS[key].get("video")==path
                if not ok:return self.reply(404,{"error":"No completed video"})
                file=OUT/key/"video.mp4";size=file.stat().st_size
                start=0;end=size-1;partial=False
                if self.headers.get("Range"):
                    import re
                    r=re.fullmatch(r"bytes=(\d+)-(\d*)",self.headers["Range"])
                    if not r:return self.reply(416,{"error":"Unsupported range"})
                    start=int(r.group(1));end=min(end,int(r.group(2))) if r.group(2) else end;partial=True
                    if start>end:return self.reply(416,{"error":"Invalid range"})
                self.send_response(206 if partial else 200);self.send_header("Content-Type","video/mp4");self.send_header("Accept-Ranges","bytes");self.send_header("Content-Length",str(end-start+1))
                if partial:self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
                self.end_headers()
                try:
                    with file.open("rb") as f:
                        f.seek(start);remaining=end-start+1
                        while remaining:
                            data=f.read(min(1024*1024,remaining))
                            if not data:break
                            self.wfile.write(data);remaining-=len(data)
                except (BrokenPipeError,ConnectionResetError):pass
                return
            self.reply(404,{"error":"Not found"})
        def do_POST(self):
            if not self.valid() or self.headers.get("X-Studio-Token")!=TOKEN:return self.reply(403,{"error":"Invalid local session"})
            path=urlsplit(self.path).path
            if path not in ("/plan","/render"):return self.reply(404,{"error":"Not found"})
            try:
                n=int(self.headers.get("Content-Length",0))
                if not 1<=n<=2_000_000:raise ValueError("Invalid request length")
                payload=json.loads(self.rfile.read(n))
                if not isinstance(payload,dict):raise ValueError("Expected JSON object")
            except (ValueError,TypeError) as e:return self.reply(400,{"error":str(e)})
            with LOCK:
                if any(j["state"]=="running" for j in JOBS.values()):return self.reply(409,{"error":"A job is already running"})
                key=uuid.uuid4().hex;job={"id":key,"state":"running","messages":[]};JOBS[key]=job
            threading.Thread(target=work,args=(job,path[1:],payload),daemon=True).start();self.reply(202,{"id":key})
    url=f"http://{allowed}";server=ThreadingHTTPServer(("127.0.0.1",port),H)
    print(f"Local studio: {url}",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
