"""Run a local HTTP integration smoke test in an isolated temporary directory."""
import http.client,json,os,re,shutil,socket,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

def main():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);(root/"examples/v5").mkdir(parents=True)
        shutil.copy2(ROOT/"examples/adaptive-camera.json",root/"examples/adaptive-camera.json")
        with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        code="from studio.v5.config import load; from studio.v5.ui import _serve; from pathlib import Path; import sys; root=Path(sys.argv[2]); _serve(load(),int(sys.argv[1]),root,root/'output')"
        child=subprocess.Popen([sys.executable,"-c",code,str(port),str(root)],cwd=ROOT,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def req(method,path,payload=None,token=None):
            c=http.client.HTTPConnection("127.0.0.1",port,timeout=4)
            headers={}
            if payload is not None:headers["Content-Type"]="application/json"
            if token:headers["X-V5-Session"]=token
            try:
                c.request(method,path,None if payload is None else json.dumps(payload),headers=headers)
                response=c.getresponse();return response.status,response.read()
            finally:c.close()
        try:
            for _ in range(50):
                try:
                    status,html=req("GET","/")
                    if status==200:break
                except OSError:time.sleep(.1)
            else:raise RuntimeError("Dashboard did not start")
            token=re.search(rb'const token="([^"]+)"',html).group(1).decode()
            assert b"Job history" in html
            assert req("GET","/doctor")[0]==200
            sample=json.loads(req("GET","/sample")[1])
            assert req("POST","/check",{"plan":sample})[0]==403
            status,payload=req("POST","/check",{"plan":sample},token);assert status==200
            assert "flux" in json.loads(payload)["missing"]
            status,body=req("POST","/plan",{"title":"Light and lenses","style":"documentary","format":"square","mode":"adaptive","script":"Light passes through the lens.\nThe sensor captures the picture.","brief":"","portrait":"","rights":""},token)
            assert status==202
            key=json.loads(body)["id"]
            for _ in range(80):
                q=json.loads(req("GET","/status/"+key)[1])
                if q["state"]!="running":break
                time.sleep(.1)
            assert q["state"]=="done",q
            assert len(q["plan"]["shots"])==2
            history=json.loads(req("GET","/jobs")[1]);assert history[0]["id"]==key
            assert req("GET","/artifact/"+key+"/video")[0]==404
            print("PASS: page, model preflight, token protection, sample, route check, async planning, persisted job history, artifact guard")
        finally:
            child.terminate()
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:child.kill();child.wait()

if __name__=="__main__":main()
