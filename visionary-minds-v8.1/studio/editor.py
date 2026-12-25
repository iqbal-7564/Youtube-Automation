"""Local scene compiler, captions, timeline, MP4 encoder and QA."""
from __future__ import annotations
import json, math, subprocess, tempfile, shutil, textwrap, wave
from pathlib import Path
from .core import *
from .graphics import render as graphics, font, wrap
from .models import Models,adapter

def timecode(t,ass=False):
    if ass:
        n=round(t*100);h,n=divmod(n,360000);m,n=divmod(n,6000);s,n=divmod(n,100)
        return f"{h}:{m:02}:{s:02}.{n:02}"
    n=round(t*1000);h,n=divmod(n,3600000);m,n=divmod(n,60000);s,n=divmod(n,1000)
    return f"{h:02}:{m:02}:{s:02},{n:03}"
def caption_cues(text,start,end,w,h):
    # Phrase approximation; no false word-level alignment claim.
    fs=round(min(w,h)*.052);f=font(fs)
    rows=wrap(text,f,int(w*.80)); chunks=["\n".join(rows[i:i+2]) for i in range(0,len(rows),2)]
    if not chunks:return []
    weights=[max(1,len(s.split())) for s in chunks];total=sum(weights);cursor=start;out=[]
    for s,weight in zip(chunks,weights):
        next_time=cursor+(end-start)*weight/total;out.append((cursor,min(end,next_time),s));cursor=next_time
    return out
def subtitle_files(cues,srt,ass,w,h):
    srt.write_text("\n\n".join(f"{i}\n{timecode(a)} --> {timecode(b)}\n{t}" for i,(a,b,t) in enumerate(cues,1))+"\n",encoding="utf-8")
    header=f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,{round(min(w,h)*.047)},&H00FFFFFF,&H00FFFFFF,&H000C1015,&H800C1015,-1,0,0,0,100,100,0,0,1,{max(2,round(min(w,h)*.003))},1,2,{int(w*.085)},{int(w*.085)},{int(h*.10)},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines=[]
    for a,b,t in cues:
        t=t.replace("\\","／").replace("{","｛").replace("}","｝").replace("\n",r"\N")
        lines.append(f"Dialogue: 0,{timecode(a,True)},{timecode(b,True)},Default,,0,0,0,,{t}")
    ass.write_text(header+"\n".join(lines)+"\n",encoding="utf-8")
def normalize_audio(source,out):
    media(["-y","-i",source,"-vn","-ac","1","-ar","48000","-c:a","pcm_s16le",out])
    with wave.open(str(out),"rb") as f:
        n=f.getnframes();r=f.getframerate()
    if n==0:raise ValueError("Empty narration")
    return n/r
def silence(out,seconds):
    with wave.open(str(out),"wb") as f:
        f.setparams((1,2,48000,0,"NONE",""));f.writeframes(b"\0"*(round(seconds*48000)*2))
def encode_scene(source,kind,output,w,h,frames):
    # Fit rather than distort. Full bleed center crop on moving footage; no downloaded media.
    if kind=="still":
        # Slow dolly-in. Procedural graphic text uses stationary framing below.
        vf=f"scale={w*2}:{h*2}:force_original_aspect_ratio=increase:force_divisible_by=2,crop={w*2}:{h*2},zoompan=z='1+0.055*on/{max(1,frames-1)}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={w}x{h}:fps={FPS}"
        src=["-i",source]
    elif kind=="graphic":
        vf=f"scale={w}:{h},fps={FPS}";src=["-loop","1","-framerate",str(FPS),"-i",source]
    else:
        vf=f"scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,crop={w}:{h},setsar=1,fps={FPS},tpad=stop_mode=clone:stop_duration={frames/FPS:.4f}"
        src=["-i",source]
    media(["-y","-threads","2",*src,"-vf",vf,"-an","-frames:v",str(frames),"-c:v","libx264","-preset","veryfast","-crf","20","-threads","3","-pix_fmt","yuv420p",output])
def check(video,w,h,expected,audio):
    p=probe(video);v=next((s for s in p["streams"] if s["codec_type"]=="video"),{});a=next((s for s in p["streams"] if s["codec_type"]=="audio"),{})
    d=float(p["format"]["duration"])
    checks={"resolution":(v.get("width"),v.get("height"))==(w,h),"fps":v.get("r_frame_rate")==str(FPS)+"/1","h264":v.get("codec_name")=="h264","audio_expected":a.get("codec_name")=="aac" if audio else not a,"duration":abs(d-expected)<.13}
    media(["-xerror","-i",video,"-f","null","-"]);checks["decode"]=True
    return {"checks":checks,"passed":all(checks.values()),"duration":d}
def produce(plan,plan_root,output,config,voice="silent",captions=True,preview=False,progress=print):
    plan=validate(plan); root=Path(plan_root).resolve();output=Path(output).resolve();output.parent.mkdir(parents=True,exist_ok=True)
    if output.suffix.lower()!=".mp4":raise ValueError("Output file must be .mp4")
    srt_out=output.with_suffix(".srt");report_out=output.with_suffix(".report.json")
    if any(p.exists() for p in [output,srt_out,report_out]):raise FileExistsError("Choose a fresh output name")
    if voice not in ("silent","local","provided"):raise ValueError("Unknown voice mode")
    for binary in ("ffmpeg","ffprobe"):
        if not shutil.which(binary):raise RuntimeError(f"Install {binary} and put it on PATH")
    w,h=FORMATS[plan["format"]]
    if preview:w//=2;h//=2
    model=Models(config);offset=0;timeline=[];all_cues=[];audio_on=voice!="silent"
    with tempfile.TemporaryDirectory(prefix="vm4-",dir=output.parent) as temp:
        work=Path(temp);segments=[];audios=[]
        for i,s in enumerate(plan["scenes"]):
            progress(f"Scene {i+1}/{len(plan['scenes'])}: {s['title']}")
            wav=work/f"a{i:03}.wav";vis=s["visual"]
            if voice=="local" and s["narration"]:
                raw=work/f"raw{i:03}.wav";model.speech(s["narration"],raw);secs=normalize_audio(raw,wav);source_audio="local synthetic speech"
            elif voice=="provided":
                if s["audio"]:secs=normalize_audio(local_file(root,s["audio"],"Scene narration"),wav);source_audio="operator-provided local audio"
                elif s["narration"]:raise ValueError("Provided-audio mode requires a local audio path for each narrated scene")
                else:secs=s["seconds"];silence(wav,secs);source_audio="silence"
            else:
                secs=s["seconds"];source_audio="silence"
                if audio_on:silence(wav,secs)
            if not .2<=secs<=120:raise ValueError(f"Scene {i+1}: audio must last 0.2–120 seconds")
            frames=math.ceil(secs*FPS);length=frames/FPS
            if offset+length>1800:raise ValueError("Maximum video length is 30 minutes")
            if vis in ("text","diagram","chart"):
                src=work/f"graphic{i:03}.png";graphics(plan,s,src,w,h);kind="graphic";provenance="procedural graphic"
            elif vis in ("image","footage"):
                src=local_file(root,s["asset"],vis);kind="still" if vis=="image" else "video";provenance="operator-provided local asset"
                if vis=="image":
                    # Validate and decode only an actual local raster; do not interpret as a URL/playlist.
                    from PIL import Image
                    source=work/f"image{i:03}.png"
                    with Image.open(src) as im:im.convert("RGB").save(source)
                    src=source
            elif vis=="ai_image":
                src=model.image(s["prompt"],work/f"image{i:03}.png",w,h,2026+i);kind="still";provenance="local image-model output"
            elif vis=="ai_video":
                src=adapter(config,"video",work/f"motion{i:03}.mp4",prompt=s["prompt"],width=w,height=h,seconds=length,seed=2026+i);kind="video";provenance="local video adapter output"
            elif vis=="procedural_head":
                if not audio_on or source_audio=="silence":raise ValueError("Procedural presenter requires local or supplied speech")
                from .puppet import render_presenter
                src=work/f"puppet{i:03}.mp4"
                render_presenter(wav,s["narration"],src,config.get("presenter_plates"),length,progress)
                kind="video";provenance="Original procedural CGI presenter, local audio-reactive approximate mouth poses; not a photorealistic human or phoneme-level lip sync"
            else:
                if not audio_on or source_audio=="silence":raise ValueError("Talking head requires local or supplied speech; no silent fake lip sync")
                portrait=local_file(root,s["asset"] or config.get("portrait",""),"Presenter portrait")
                src=adapter(config,"talking_head",work/f"head{i:03}.mp4",portrait=portrait,audio=wav,width=w,height=h,seconds=length);kind="video";provenance="local lip-sync adapter output (synthetic presenter)"
                if abs(duration(src)-secs)>.25:raise ValueError("Talking-head adapter duration does not match speech; inspect lip-sync output")
            clip=work/f"v{i:03}.mp4";encode_scene(src,kind,clip,w,h,frames);segments.append(clip)
            if audio_on:
                # Every scene audio occupies exactly its rounded frame interval.
                aligned=work/f"aligned{i:03}.wav";media(["-y","-i",wav,"-af","apad","-t",f"{length:.9f}","-ar","48000","-ac","1","-c:a","pcm_s16le",aligned]);audios.append(aligned)
            if captions:all_cues.extend(caption_cues(s["narration"],offset,offset+length,w,h))
            timeline.append({"title":s["title"],"visual":vis,"visual_provenance":provenance,"voice":source_audio,"start":round(offset,6),"duration":round(length,6)})
            offset+=length
        concat=work/"clips.txt";concat.write_text("".join("file '"+p.name+"'\n" for p in segments),encoding="utf-8")
        joined=work/"joined.mp4";media(["-y","-f","concat","-safe","1","-i",concat,"-c","copy",joined],cwd=work)
        subtitle_files(all_cues,work/"captions.srt",work/"captions.ass",w,h)
        cmd=["-y","-i",joined]
        if audio_on:
            with wave.open(str(work/"narration.wav"),"wb") as combined:
                combined.setparams((1,2,48000,0,"NONE",""))
                for a in audios:
                    with wave.open(str(a),"rb") as inp:combined.writeframes(inp.readframes(inp.getnframes()))
            cmd += ["-i",work/"narration.wav","-map","0:v","-map","1:a","-af","loudnorm=I=-16:LRA=11:TP=-1.5","-c:a","aac","-b:a","160k"]
        else:cmd+=["-an"]
        if all_cues:cmd+=["-vf","ass=captions.ass","-c:v","libx264","-preset","veryfast","-crf","19","-threads","3","-pix_fmt","yuv420p"]
        else:cmd+=["-c:v","copy"]
        progress("Finishing and decoding final export")
        finished=work/"final.mp4";cmd+=["-movflags","+faststart","-t",f"{offset:.9f}",finished];media(cmd,cwd=work)
        q=check(finished,w,h,offset,audio_on)
        if not q["passed"]:raise RuntimeError(f"Technical quality check failed: {q}")
        report={"studio":"V4.0","title":plan["title"],"format":plan["format"],"style":plan["style"],"resolution":[w,h],"preview":preview,"voice_mode":voice,"timeline":timeline,"qa":q,"sha256":sha(finished),"rendering":"local; configured third-party adapters require independent offline verification","captions":"Approximate phrase timing, not forced alignment" if captions else "disabled","editorial_review":"Required: factual claims, rights, visual realism and lip sync are not established by technical QA.","notes":plan["notes"],"published":False,"music":"none added"}
        shutil.copyfile(finished,output);shutil.copyfile(work/"captions.srt",srt_out);write_json(report_out,report)
    progress(f"Done: {output}")
    return report
