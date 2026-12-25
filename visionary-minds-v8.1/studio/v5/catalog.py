"""Opt-in catalogue of authorized local visual media. No network or retrieval."""
from __future__ import annotations
from pathlib import Path
import re
from studio.core import read_json,clean,local_file,probe
from .director import words
from .spec import validate,path_field

def select_assets(plan,catalog_path):
    path=Path(path_field(str(catalog_path),"asset catalog",False)).expanduser().resolve()
    raw=read_json(path)
    if not isinstance(raw,list) or len(raw)>2000:raise ValueError("Asset catalog must be a list of at most 2000 entries")
    entries=[]
    for idx,e in enumerate(raw):
        if not isinstance(e,dict) or set(e)!={"path","type","tags","rights"}:raise ValueError(f"Catalog entry {idx+1}: expected path, type, tags, rights")
        mode=e["type"]
        if mode not in ("image","video"):raise ValueError("Catalog asset type must be image or video")
        rights=clean(e["rights"],"asset permission",600)
        f=local_file(path.parent,path_field(e["path"],"catalog asset",False),"catalog asset")
        if mode=="image" and f.suffix.lower() not in (".png",".jpeg",".jpg",".webp",".bmp"):raise ValueError("Expected a supported local raster image")
        if mode=="video" and f.suffix.lower() not in (".mp4",".mov",".mkv",".webm"):raise ValueError("Expected a supported local video file")
        tags=e["tags"]
        if not isinstance(tags,list) or not 1<=len(tags)<=30:raise ValueError("Assets need 1–30 descriptive tags")
        tags=[clean(t,"asset tag",100).lower() for t in tags]
        entries.append((f,mode,tags,rights))
    used=set()
    for shot in plan["shots"]:
        graphic=shot["route"] in ("diagram","comparison","chart","timeline","text")
        if shot["route"]!="photo" and not graphic:continue
        if graphic and (plan.get("visual_profile")!="cinematic" or shot.get("background")):continue
        scene=words(shot["narration"]);narr=" ".join(re.findall(r"[a-z0-9]+",shot["narration"].lower()))
        ranked=[]
        for f,mode,tags,rights in entries:
            if graphic and mode!="image":continue
            phrase=max((len(words(t)) for t in tags if len(words(t))>=2 and re.search(r"\b"+re.escape(" ".join(re.findall(r"[a-z0-9]+",t)))+r"\b",narr)),default=0)
            matched=set().union(*(words(t) for t in tags))&scene
            matched-=set("a an the this that of to in is are and or with it as by from on for at how".split())
            # Require a two-word phrase or at least two distinct scene word matches.
            if phrase<2 and len(matched)<2:continue
            if mode=="video":
                # Estimated duration to screen candidate clips; final timing uses actual ASR and strict audio length checks.
                duration=float(probe(f)["format"]["duration"])
                if duration<max(3,len(shot["narration"].split())/1.6+1):continue
            ranked.append((f not in used,phrase,len(matched),mode=="video",str(f),f,mode,rights))
        if not ranked:continue
        ranked.sort(reverse=True);_,phrase,count,_,_,f,mode,rights=ranked[0];used.add(f)
        if graphic:
            shot.update(background=str(f),background_rights=rights,rationale=shot["rationale"]+f" Context plate: {count} scene tags; original graphic retained.")
            continue
        shot.update(route="asset_"+mode,asset=str(f),rights=rights,prompt="",visual_intent="authorized local "+mode+" B-roll",rationale=f"Opt-in local catalog match: {count} scene keywords; exact tag phrase length {phrase}. User-declared asset provenance retained.")
    return validate(plan)
