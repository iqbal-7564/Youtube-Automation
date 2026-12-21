"""Local, deterministic cinematic Shorts rendering. No generative service calls."""
from __future__ import annotations
import array
import hashlib
import json
import logging
import math
import re
import shutil
import subprocess
import time
from pathlib import Path

log = logging.getLogger(__name__)
FPS = 30
STYLES = {
    "SPACE": ("0x64D9FF", "eq=contrast=1.08:saturation=1.10:brightness=0.012,colorbalance=bs=.035:rm=-.015"),
    "OCEAN": ("0x80E8FF", "eq=contrast=1.05:saturation=1.14:brightness=.018,colorbalance=bs=.035:gs=.025"),
    "NATURE": ("0xB7F18B", "eq=contrast=1.04:saturation=1.13:brightness=.012,colorbalance=rs=.025:gs=.015"),
    "ANIMALS": ("0xFFCB78", "eq=contrast=1.05:saturation=1.10:brightness=.01,colorbalance=rs=.025"),
    "SCIENCE": ("0x9DFFCC", "eq=contrast=1.06:saturation=1.06:brightness=.012"),
}
STOP = set("a an the of to in on at for and or is are was were be been what why how would could can does do did it its this that really explained close up detail view cinematic dramatic wide shot realistic photo image video photography footage background beautiful amazing nature abstract illustration concept".split())

def words(s):
    return {w[:-1] if len(w)>4 and w.endswith("s") else w for w in re.findall(r"[a-z0-9]+", str(s).lower()) if len(w)>2 and w not in STOP}

def relevance(query, metadata):
    """Lexical metadata evidence, not a visual recognition model."""
    q, m = words(query), words(metadata)
    overlap = q & m
    if not q or not overlap: return 0.0
    # For multiword subjects, reject matches on only one generic word.
    if len(q) >= 2 and len(overlap) < 2: return 0.0
    return len(overlap)/len(q)

def read_json(path, default):
    if not path.exists(): return default
    return json.loads(path.read_text(encoding="utf-8-sig"))

def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)

def file_hash(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024), b""): h.update(chunk)
    return h.hexdigest()

def adaptive(logs, intent):
    """Require distinct measured Shorts with meaningful view counts."""
    try:
        rows = read_json(logs/"video_results.json", [])
        selected = {}
        for r in rows:
            if (r.get("profile") == "shorts" and r.get("intent") == intent
                and r.get("analytics_fetched") is True and r.get("video_id")
                and isinstance(r.get("lifetime_views"), (int,float)) and r["lifetime_views"] >= 100
                and isinstance(r.get("avg_view_pct"), (int,float)) and 0 < r["avg_view_pct"] <= 300
                and isinstance(r.get("retention_at_25pct"), (int,float)) and 0 <= r["retention_at_25pct"] <= 300):
                selected[r["video_id"]] = r
        recent = list(selected.values())[-20:]
        if len(recent) < 5: return {"mode":"default","samples":len(recent)}
        early = sum(r["retention_at_25pct"] for r in recent)/len(recent)
        return {"mode":"faster_hook" if early < 65 else "default", "samples":len(recent), "early_retention":round(early,1)}
    except (OSError, ValueError, TypeError, AttributeError):
        return {"mode":"default","samples":0}

def timing(timeline):
    return [(s["start_ms"],s["end_ms"],s["duration_ms"]) for s in timeline["scenes"]]

def frame_boundaries(timeline):
    times = timing(timeline)
    cursor = 0
    bounds = [0]
    for start,end,dur in times:
        if start != cursor or end-start != dur or dur <= 0:
            raise ValueError("Non-contiguous locked narration timeline")
        bounds.append(round(end*FPS/1000)); cursor=end
    if abs(cursor/1000-timeline["total_duration_seconds"]) > .002 or not 15 <= cursor/1000 <= 30:
        raise ValueError("Invalid locked Shorts duration")
    return bounds

def concept(scene):
    narration = scene.get("script_text","")
    for kw in scene.get("visual_keywords",[]):
        kw = str(kw).strip()
        if (3 <= len(kw) <= 23 and words(kw) and re.fullmatch(r"[A-Za-z0-9 ]+",kw)
            and re.search(r"\b"+re.escape(kw)+r"\b",narration,re.I)):
            return kw.upper()
    # A spoken shared keyword is also safe as a short concept label.
    for token in re.findall(r"[A-Za-z]{5,18}",narration):
        if words(token) & words(" ".join(map(str,scene.get("visual_keywords",[])))): return token.upper()
    return ""

def choose_music(directory):
    # Stable selection; exact same file is passed to the mixer.
    for ext in ("*.mp3","*.wav","*.m4a"):
        candidates=sorted(directory.glob(ext))
        if candidates: return candidates[0]
    return None

def detect_beats(music, duration):
    """Transient detector on actual looped PCM, deliberately abstains on ambient pads."""
    if not music: return []
    try:
        raw=subprocess.check_output(["ffmpeg","-v","error","-stream_loop","-1","-i",str(music),
            "-t",str(duration),"-vn","-ac","1","-ar","8000","-f","s16le","-"],timeout=30)
        pcm=array.array("h"); pcm.frombytes(raw)
        import sys
        if sys.byteorder != "little": pcm.byteswap()
        rms=[math.sqrt(sum(x*x for x in pcm[i:i+160])/160) for i in range(0,len(pcm)-159,160)]
        if len(rms)<20 or max(rms)<80: return []
        peaks=[]
        for i in range(10,len(rms)-2):
            avg=sum(rms[i-10:i])/10
            if rms[i]>max(120,avg*2.1,max(rms)*.12) and rms[i]>rms[i-1]*1.35:
                t=i*.02
                if not peaks or t-peaks[-1]>=.28: peaks.append(t)
        return peaks if len(peaks)>=3 else []
    except (OSError,subprocess.SubprocessError,ValueError): return []

def plan(timeline, intent, logs, music=None):
    bounds=frame_boundaries(timeline)
    timeline["v33"]={"intent":intent,"adaptive":adaptive(logs,intent),"beats":detect_beats(music,timeline["total_duration_seconds"]),
                     "locked":timing(timeline),"frames":bounds[-1]}
    for i,sc in enumerate(timeline["scenes"]):
        label=sc.get("segment_label","CORE")
        motion="push" if label in ("HOOK","PAYOFF") else ("pull" if i%2 else "drift")
        sc["v33_edit"]={"motion":motion,"concept":concept(sc),"frames":bounds[i+1]-bounds[i],
                        "start_frame":bounds[i],"transition":"cut"}
    return timeline

def cut_frame(sc, settings):
    e=sc["v33_edit"]; n=e["frames"]
    fraction=.38 if sc.get("segment_label")=="HOOK" and settings["adaptive"]["mode"]=="faster_hook" else .50
    target=round(n*fraction)
    candidates=[round(t*FPS)-e["start_frame"] for t in settings["beats"]]
    candidates=[f for f in candidates if 24<=f<=n-24 and abs(f-target)<=12]
    return min(candidates,key=lambda f:abs(f-target)) if candidates else max(24,min(n-24,target))

def run(cmd):
    result=subprocess.run(cmd,capture_output=True,text=True,timeout=240)
    if result.returncode: raise RuntimeError("V3.3 FFmpeg: "+result.stderr[-1800:])

def probe(path):
    return json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)],timeout=25))

def video_frames(path):
    data=probe(path)
    v=next(s for s in data["streams"] if s["codec_type"]=="video")
    return int(v.get("nb_frames") or round(float(v["duration"])*FPS))

def _render_clip(src, dest, frames, w,h, style,motion, title="", transition=False):
    accent,grade=style
    # Eased zoom curves, centered crop with small directional offset; no time stretching.
    ease=f"(1-cos(PI*min(on/{max(1,frames-1)},1)))/2"
    z={"push":f"1.02+0.13*{ease}","pull":f"1.15-0.12*{ease}","drift":f"1.08+0.025*{ease}"}[motion]
    x="iw/2-iw/zoom/2" if motion!="drift" else f"(iw-iw/zoom)*(0.25+0.5*{ease})"
    vf=[f"fps={FPS}",f"scale={w}:{h}:force_original_aspect_ratio=increase",f"crop={w}:{h}",
        f"zoompan=z='{z}':x='{x}':y='ih/2-ih/zoom/2':d=1:s={w}x{h}:fps={FPS}",
        "setsar=1",grade]
    if title:
        # Kinetic concept card in upper safe zone, never a new factual claim.
        vf.append(f"drawtext=text='{title}':fontsize={max(16,round(w*.041))}:fontcolor=white:"
                  f"box=1:boxcolor=0x101820@0.83:boxborderw={max(5,w//90)}:"
                  f"x='{w*.075:.0f}-({w*.20:.0f})*max(0,1-t/0.30)':y={h*.22:.0f}:"
                  "alpha='min(1,t/0.20)'")
        vf.append(f"drawtext=text='|':fontsize={max(22,round(w*.07))}:fontcolor={accent}:"
                  f"x={w*.045:.0f}:y={h*.211:.0f}:alpha='min(1,t/0.20)'")
    if transition:
        # Soft exposure ramp at a matched cut, no black frames or time overlap.
        vf.append("eq=brightness='0.045*max(0,1-t/0.16)':eval=frame")
    inputs=["-stream_loop","-1","-i",str(src)] if src.suffix.lower()==".mp4" else ["-loop","1","-framerate","30","-i",str(src)]
    run(["ffmpeg","-v","error","-y","-filter_threads","2",*inputs,"-an","-vf",",".join(vf),
         "-frames:v",str(frames),"-c:v","libx264","-threads","2","-preset","veryfast","-crf","18",
         "-pix_fmt","yuv420p",str(dest)])
    if video_frames(dest)!=frames: raise RuntimeError("Clip frame count drift")

def concat(parts,out):
    # Relative simple generated filenames avoid Windows/Unix path escaping.
    listing=out.parent/"v33_concat.txt"
    if any(p.parent!=out.parent or not re.fullmatch(r"[A-Za-z0-9_.-]+",p.name) for p in parts):
        raise ValueError("Invalid concat paths")
    listing.write_text("\n".join("file '"+p.name+"'" for p in parts)+"\n",encoding="utf-8")
    run(["ffmpeg","-v","error","-y","-f","concat","-safe","1","-i",str(listing),"-c","copy",str(out)])

def render(timeline,temp):
    settings=timeline["v33"]
    if timing(timeline)!=[tuple(x) for x in settings["locked"]]: raise RuntimeError("Locked audio timing changed")
    w,h=timeline["width"],timeline["height"]
    style=STYLES.get(settings["intent"],STYLES["SCIENCE"])
    dest=temp/"scenes_v33";dest.mkdir(parents=True,exist_ok=True)
    all_parts=[]
    for i,sc in enumerate(timeline["scenes"]):
        e=sc["v33_edit"]; n=e["frames"]
        assets=[sc["visual_file"]]+sc.get("extra_visual_files",[])[:1]
        if any(Path(name).name!=name or not (temp/"visuals"/name).is_file() for name in assets): raise RuntimeError("Missing footage")
        if any(file_hash(temp/"visuals"/name)!=entry["sha256"] for name,entry in zip(assets,sc["v33_assets"])) or len(assets)!=len(sc["v33_assets"]):
            raise RuntimeError("Footage content changed after selection")
        split=len(assets)>1 and n>=72
        cuts=[cut_frame(sc,settings),n] if split else [n]
        dissolve=split and all(not name.endswith(".mp4") for name in assets) and sc.get("segment_label") not in ("HOOK","PAYOFF") and not e.get("force_cut")
        e["transition"]="dissolve" if dissolve else ("matched_cut" if split else "cut")
        e["cut_frame"]=cuts[0] if split else None
        e["beat_matched"]=bool(split and not dissolve and any(abs((e["start_frame"]+cuts[0])/FPS-b)<=.018 for b in settings["beats"]))
        prev=0; scene_parts=[]
        for j,end in enumerate(cuts):
            out=dest/f"v33_{i}_{j}.mp4"
            _render_clip(temp/"visuals"/assets[j],out,end-prev+(6 if dissolve and j==0 else 0),w,h,style,
                         e["motion"] if j==0 else "pull", e["concept"] if j==0 and i>0 else "",
                         transition=bool(j and not dissolve and not e.get("force_cut") and sc.get("segment_label")!="HOOK"))
            scene_parts.append(out);prev=end
        if dissolve:
            out=dest/f"v33_{i}_dissolve.mp4"
            run(["ffmpeg","-v","error","-y","-filter_complex_threads","2","-i",str(scene_parts[0]),"-i",str(scene_parts[1]),
                 "-filter_complex",f"[0:v][1:v]xfade=transition=fade:duration=0.2:offset={cuts[0]/FPS:.8f},format=yuv420p",
                 "-frames:v",str(n),"-an","-c:v","libx264","-threads","2","-preset","veryfast","-crf","18",str(out)])
            if video_frames(out)!=n: raise RuntimeError("Dissolve frame count drift")
            all_parts.append(out)
        else: all_parts.extend(scene_parts)
    assembled=dest/"assembled_v33.mp4"
    concat(all_parts,assembled)
    if video_frames(assembled)!=settings["frames"]: raise RuntimeError("Assembled frame count drift")
    return assembled

def creative_check(timeline, output):
    """Hard checks are observable, not a viral-score predictor."""
    bounds=frame_boundaries(timeline)
    if timing(timeline)!=[tuple(x) for x in timeline["v33"]["locked"]]: raise RuntimeError("Timing drift")
    seen=set(); sources=[]
    for sc in timeline["scenes"]:
        entries=sc.get("v33_assets",[])
        if not entries or len(entries)!=1+len(sc.get("extra_visual_files",[])): raise RuntimeError("Missing source provenance")
        for entry in entries:
            if entry["score"]<.5 or entry["id"] in seen or entry["sha256"] in seen:
                raise RuntimeError("Irrelevant or repeated source")
            seen.update((entry["id"],entry["sha256"]));sources.append(entry)
    if not any(sc["clip_type"]=="video" for sc in timeline["scenes"]):
        raise RuntimeError("Creative gate: no genuine moving footage")
    data=probe(output); v=next(s for s in data["streams"] if s["codec_type"]=="video")
    if abs(float(data["format"]["duration"])-timeline["total_duration_seconds"])>.12:
        raise RuntimeError("Final duration drift")
    a=next((s for s in data["streams"] if s["codec_type"]=="audio"),None)
    if not a: raise RuntimeError("Missing audio")
    if "duration" in a and abs(float(a["duration"])-timeline["total_duration_seconds"])>.12: raise RuntimeError("Final audio duration drift")
    if "duration" in v and abs(float(v["duration"])-timeline["total_duration_seconds"])>.12: raise RuntimeError("Final video duration drift")
    if int(v["width"])!=timeline["width"] or int(v["height"])!=timeline["height"]: raise RuntimeError("Wrong dimensions")
    return {"version":"3.3","sources":sources,"frames":bounds[-1],"adaptive":timeline["v33"]["adaptive"],
            "detected_transients":len(timeline["v33"]["beats"]),"beat_matched_cuts":sum(bool(s["v33_edit"].get("beat_matched")) for s in timeline["scenes"]),
            "edits":[s["v33_edit"] for s in timeline["scenes"]]}
