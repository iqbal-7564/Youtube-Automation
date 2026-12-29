"""Add portrait Pexels clips, one search per script line, to the footage catalog.
Needs PEXELS_API_KEY. Without it, or on any failure, the render uses its usual images.
"""
import argparse,json,os,re,subprocess,sys,urllib.parse,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from studio.v9.editorial import digest,terms

API="https://api.pexels.com/v1/videos/search"
WEAK=set("every begins first then whereas which their there these those from into with that this they them when about other another during after before because while through called using makes create more less than also often just very some many".split())

def query_for(line):
    keep=terms(line)-WEAK
    words=[x for x in re.findall(r"[a-z]+",line.lower()) if x in keep and len(x)>2]
    return " ".join(list(dict.fromkeys(words))[:3])

def search(query,key):
    url=API+"?"+urllib.parse.urlencode({"query":query,"orientation":"portrait","per_page":10})
    req=urllib.request.Request(url,headers={"Authorization":key,"User-Agent":"VisionaryMinds/9.0"})
    with urllib.request.urlopen(req,timeout=30) as r:return json.load(r)["videos"]

def best_file(video):
    ok=[f for f in video["video_files"] if f.get("file_type")=="video/mp4" and (f.get("width") or 0)>=720 and (f.get("height") or 0)>(f.get("width") or 0)]
    return min(ok,key=lambda f:abs(f["width"]-1080)) if ok else None

def download(url,target):
    subprocess.run(["curl","--fail","--silent","--show-error","--location","--proto","=https","--max-time","120","--max-filesize","120000000","-o",str(target),url],check=True)

def fetch(script,out,key):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);catalog=out/"catalog.json"
    rows=json.loads(catalog.read_text()) if catalog.is_file() else []
    used={r["source_url"] for r in rows};added=0
    for line in [x.strip() for x in Path(script).read_text(encoding="utf-8").splitlines() if x.strip()]:
        query=query_for(line)
        if len(query.split())<2:continue
        need=max(4,len(line.split())/1.5+2)
        try:
            for video in search(query,key):
                f=best_file(video)
                if not f or video["duration"]<need or video["url"] in used:continue
                target=out/f"pexels-{int(video['id'])}.mp4"
                download(f["link"],target)
                rows.append({"path":target.name,"tags":[query],"license":"Pexels","creator":video["user"]["name"],"source_url":video["url"],"sha256":digest(target)})
                used.add(video["url"]);added+=1;break
        except Exception as exc:
            print(f"Stock search skipped for '{query}': {type(exc).__name__}",file=sys.stderr)
    catalog.write_text(json.dumps(rows,indent=2),encoding="utf-8")
    print(f"Added stock clips: {added}")
    return added

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--script",required=True);p.add_argument("--output-dir",required=True);a=p.parse_args()
    key=os.environ.get("PEXELS_API_KEY","").strip()
    if key:fetch(a.script,a.output_dir,key)
    else:print("PEXELS_API_KEY not set; skipping stock footage.")
