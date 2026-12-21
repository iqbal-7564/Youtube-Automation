"""Bounded free stock search. Only provider metadata matches qualify."""
from __future__ import annotations
import hashlib
import logging
import os
import time
from pathlib import Path
from urllib.parse import urlparse, unquote
import requests
from editing_v33 import words,relevance,read_json,atomic_json,file_hash,probe
log=logging.getLogger(__name__)

def queries(scene):
    narration=words(scene.get("script_text",""))
    keywords=scene.get("visual_keywords") or [scene.get("visual_keyword","")]
    # Prefer scene phrases with a narration anchor, rather than generic cinematic words.
    scored=[]
    for kw in keywords[:8]:
        kw=" ".join(str(kw).split()[:5])
        q=words(kw)
        if q and q & narration: scored.append((len(q & narration),kw))
    result=[q for _,q in sorted(scored,key=lambda p:-p[0])][:2]
    # A small explicit vocabulary supplies literal subject anchors when the
    # scene planner returned only generic/cinematic terms.
    for q in ("black hole","solar system","neutron star","milky way","coral reef",
              "ocean","moon","sun","photosynthesis","octopus","volcano","gravity",
              "lightning","tardigrade","forest","shark","earth","brain","DNA"):
        if len(result)>=2: break
        if words(q)<=narration and not any(words(q)<=words(x) for x in result): result.append(q)
    return result

def candidates(provider,query):
    key=os.getenv("PIXABAY_API_KEY" if provider=="pixabay" else "PEXELS_API_KEY","")
    if not key: return []
    params={"query":query,"per_page":15}
    if provider=="pexels-video": url="https://api.pexels.com/videos/search"; params["orientation"]="portrait"
    elif provider=="pexels-photo": url="https://api.pexels.com/v1/search"
    else:
        url="https://pixabay.com/api/";params={"key":key,"q":query,"per_page":15,"image_type":"photo","safesearch":"true","min_width":720}
    try:
        r=requests.get(url,params=params,headers={} if provider=="pixabay" else {"Authorization":key},timeout=15)
        if not r.ok:
            log.warning("Stock %s HTTP %s",provider,r.status_code);return []
        data=r.json()
    except (requests.RequestException,ValueError): return []
    out=[]
    for item in data.get({"pexels-video":"videos","pexels-photo":"photos","pixabay":"hits"}[provider],[]):
        ident=item.get("id")
        if not ident: continue
        meta=(" ".join(str(item.get(k,"")) for k in ("alt","tags"))+" "+unquote(urlparse(str(item.get("url") or item.get("pageURL") or "")).path).replace("-"," "))
        score=relevance(query,meta)
        if score<.5: continue
        if provider=="pexels-video":
            files=[f for f in item.get("video_files",[]) if f.get("file_type")=="video/mp4" and 720<=min(f.get("width") or 0,f.get("height") or 0) and max(f.get("width") or 0,f.get("height") or 0)<=2160]
            if not files or (item.get("duration") or 0)<3: continue
            f=max(files,key=lambda f:(f["height"]>f["width"],min(f["width"]*f["height"],2073600)))
            url=f.get("link");kind="video"
        elif provider=="pexels-photo":
            url=item.get("src",{}).get("large2x");kind="image"
        else:
            url=item.get("largeImageURL");kind="image"
        if not url: continue
        out.append({"id":provider+":"+str(ident),"score":score,"query":query,"metadata":meta[:400],
                    "source_page":item.get("url") or item.get("pageURL") or "", "url":url,"kind":kind})
    return sorted(out,key=lambda c:-c["score"])

def download(candidate,path,old_hashes,known):
    url=candidate["url"];host=urlparse(url).hostname or ""
    if urlparse(url).scheme!="https" or not any(host==d or host.endswith("."+d) for d in ("pexels.com","pixabay.com")): return None
    tmp=path.with_suffix(".part")
    try:
        start=time.monotonic();size=0
        with requests.get(url,stream=True,timeout=(8,12),allow_redirects=False) as r:
            if r.status_code!=200: return None
            with tmp.open("wb") as f:
                for chunk in r.iter_content(65536):
                    size+=len(chunk)
                    if size>35*1024*1024 or time.monotonic()-start>35: return None
                    f.write(chunk)
        if size<5000: return None
        digest=file_hash(tmp)
        with tmp.open("rb") as f: old=hashlib.md5(f.read(65536)).hexdigest()
        if digest in known or old in old_hashes: return None
        if candidate["kind"]=="video":
            streams=probe(tmp)["streams"];v=next(s for s in streams if s["codec_type"]=="video")
            if min(v["width"],v["height"])<720 or float(v.get("duration") or 0)<2.5: return None
        else:
            from PIL import Image
            with Image.open(tmp) as img:
                if min(img.size)<540 or max(img.size)<960: return None
                img.verify()
        tmp.replace(path)
        return {**{k:v for k,v in candidate.items() if k!="url"},"sha256":digest,"legacy_hash":old,"file":path.name}
    except Exception as exc:
        log.warning("Stock asset rejected: %s",type(exc).__name__);return None
    finally: tmp.unlink(missing_ok=True)

def fetch(timeline,directory,logs):
    directory.mkdir(parents=True,exist_ok=True)
    memory_path=logs/"v33_asset_memory.json"
    memory=read_json(memory_path,[])
    if not isinstance(memory,list): raise ValueError("Invalid asset memory")
    ids={a["id"] for a in memory};hashes={a["sha256"] for a in memory}
    old=set(read_json(logs/"used_images.json",[])) | {a["legacy_hash"] for a in memory if "legacy_hash" in a}
    for sc in timeline["scenes"]:
        qs=queries(sc)
        if not qs: raise RuntimeError(f"No narration-aligned visual phrase for scene {sc['scene_id']}")
        found=[]; attempts=0; downloads=0
        for q in qs:
            for provider in ("pexels-video","pexels-photo","pixabay"):
                if len(found)>=2 or attempts>=4 or downloads>=5: break
                attempts+=1
                for c in candidates(provider,q)[:6]:
                    if c["id"] in ids: continue
                    if downloads>=5: break
                    downloads+=1
                    ext=".mp4" if c["kind"]=="video" else ".jpg"
                    path=directory/f"v33_scene_{sc['scene_id']}_{len(found)}{ext}"
                    entry=download(c,path,old,hashes)
                    if not entry: continue
                    found.append(entry);ids.add(entry["id"]);hashes.add(entry["sha256"]);old.add(entry["legacy_hash"])
                    memory.append({k:v for k,v in entry.items() if k!="file"})
                    atomic_json(memory_path,memory)
                    if len(found)>=2: break
                if len(found)>=2: break
            if len(found)>=2: break
        if not found: raise RuntimeError(f"No verified stock footage for scene {sc['scene_id']}")
        sc.update(visual_file=found[0]["file"],clip_type=found[0]["kind"],clip_score=found[0]["score"],
                  extra_visual_files=[e["file"] for e in found[1:]],v33_assets=found,retry_count=0)
    return timeline
