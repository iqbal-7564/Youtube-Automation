"""One continuous audio track, actual ASR timing or explicitly labelled preview estimate.
No per-word spelling/time synthesis is represented as forced alignment.
"""
from __future__ import annotations
import re,difflib,math,wave
import numpy as np
from studio.core import media,FPS
def words(text):return re.findall(r"[\w]+(?:['’][\w]+)?",text,flags=re.UNICODE)
def norm(word):return re.sub(r"[^\w]","",word.casefold())
def audio_seconds(path):
    with wave.open(str(path),"rb") as f:return f.getnframes()/f.getframerate()
def normalize(source,dest):
    media(["-y","-i",source,"-vn","-ac","1","-ar","48000","-c:a","pcm_s16le",dest])
    d=audio_seconds(dest)
    if not .2<=d<=1800:raise ValueError("Narration duration must be .2–1800 seconds")
    with wave.open(str(dest),"rb") as f:
        x=np.frombuffer(f.readframes(f.getnframes()),dtype="<i2")
        if not np.any(np.abs(x.astype(np.int32))>20):raise ValueError("Narration is silent")
    return d
def align(shots,actual,duration,coverage_floor=.88,estimated=False):
    expected=[];ranges=[]
    for s in shots:
        a=len(expected);expected+=words(s["narration"]);ranges.append((a,len(expected)))
    if any(a==b for a,b in ranges):raise ValueError("Every narrated shot must contain words")
    n=len(expected);mapping={}
    if not estimated:
        seen=[];last=-1.0
        for item in actual:
            a=float(item["start"]);b=float(item["end"])
            if not math.isfinite(a) or not math.isfinite(b) or a<0 or b<a or b>duration+.4 or a+0.05<last:raise ValueError("Invalid ASR timestamps")
            last=a
            for t in words(item["word"]):seen.append((norm(t),max(0,a),min(duration,b)))
        if not seen:raise RuntimeError("No ASR words returned")
        sm=difflib.SequenceMatcher(a=[norm(t) for t in expected],b=[t[0] for t in seen],autojunk=False)
        for block in sm.get_matching_blocks():
            for j in range(block.size):mapping[block.a+j]=(seen[block.b+j][1],seen[block.b+j][2])
        coverage=len(mapping)/n
        if coverage<coverage_floor:raise RuntimeError(f"Spoken-word match too low: {coverage:.1%}; review script/audio, transcription and pronunciation")
        # Require matched words in every shot. Missing words remain estimated and are reported.
        for a,b in ranges:
            if not any(k in mapping for k in range(a,b)):raise RuntimeError("No aligned words for one storyboard shot")
    else:coverage=None
    if estimated:
        bounds=np.linspace(0,duration,n+1)
        times=[(float(bounds[i]),float(bounds[i+1]),False) for i in range(n)]
    else:
        ip=np.array(sorted(mapping),dtype=float)
        starts=np.interp(np.arange(n),ip,[mapping[int(i)][0] for i in ip])
        ends=np.interp(np.arange(n),ip,[mapping[int(i)][1] for i in ip])
        times=[(float(starts[i]),float(max(starts[i],ends[i])),i in mapping) for i in range(n)]
    # Boundaries lie in gaps between adjacent shots; round to frame boundaries.
    boundaries=[0]
    total_frames=math.ceil(duration*FPS)
    for a,b in ranges[:-1]:
        t=(times[b-1][1]+times[b][0])/2
        f=round(t*FPS)
        if f<=boundaries[-1] or f>=total_frames:raise RuntimeError("Shot boundary collapsed; review timing or merge short lines")
        boundaries.append(f)
    boundaries.append(total_frames)
    result=[]
    for i,(a,b) in enumerate(ranges):
        start,end=boundaries[i]/FPS,boundaries[i+1]/FPS
        if end-start<.4:raise RuntimeError("Shot shorter than .4s; regroup spoken lines")
        result.append({"id":shots[i]["id"],"start":start,"end":end,"frames":boundaries[i+1]-boundaries[i]})
    # Use ASR-derived intended transcript word times; interpolated unmatched words explicitly label.
    tokens=[]
    for i,(a,b) in enumerate(ranges):
        for j in range(a,b):tokens.append({"word":expected[j],"start":times[j][0],"end":times[j][1],"matched":times[j][2],"shot_id":shots[i]["id"]})
    return result,tokens,{"method":"estimated-preview" if estimated else "local-ASR-transcript-match","coverage":coverage,"matched_words":len(mapping),"expected_words":n,"total_frames":total_frames,"not_forced_alignment":True}
def cues(tokens,shots_timing,maximum=6):
    """Balanced short captions, never combine narration from different shots."""
    if not 2<=maximum<=12:raise ValueError("Caption maximum words must be 2–12")
    out=[]
    for shot in shots_timing:
        start,end=shot["start"],shot["end"]
        # Exact logical shot IDs for new alignments; midpoint fallback for old timing data.
        parts=[t for t in tokens if t.get("shot_id")==shot["id"] or ("shot_id" not in t and start<=(t["start"]+t["end"])/2<end)]
        if not parts:continue
        groups=math.ceil(len(parts)/maximum);base,remainder=divmod(len(parts),groups);i=0
        for j in range(groups):
            size=base+(j<remainder);part=parts[i:i+size];i+=size
            a=max(start,part[0]["start"]);b=min(end,part[-1]["end"])
            if b<=a:continue
            out.append((a,b," ".join(x["word"] for x in part)))
    # Clip overlapping ASR estimates without spilling into another visual scene.
    for i in range(len(out)-1):
        a,b,t=out[i];out[i]=(a,min(b,out[i+1][0]),t)
    return [(a,b,t) for a,b,t in out if b>a]
