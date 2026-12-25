"""Offline-first video engine. Render locally, no visual API calls."""
from __future__ import annotations
import argparse, hashlib, json, math, os, shutil, subprocess, tempfile, time, wave
from pathlib import Path
from dataclasses import asdict
from .catalog import CATALOG,get_lesson
from .visuals import W,H,VISUALS,render
FPS=30
RATE=48000
SAMPLES_PER_FRAME=RATE//FPS
ROOT=Path(__file__).resolve().parent.parent
def call(*args,**kw):
    return subprocess.run([str(a) for a in args],check=True,stdin=subprocess.DEVNULL,**kw)
def write_json(path,obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+".tmp");tmp.write_text(json.dumps(obj,indent=2,ensure_ascii=False),encoding="utf-8");tmp.replace(path)
def checksum(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
def get_probe(path):
    return json.loads(call("ffprobe","-v","error","-show_streams","-show_format","-of","json",path,capture_output=True).stdout)
def validate_lesson(lesson):
    if len(lesson.scenes)<3 or len(lesson.scenes)>6 or not lesson.sources:raise ValueError("Lesson requires 3–6 sourced scenes")
    for scene in lesson.scenes:
        if scene.visual=="construction":
            from .construction import validate_spec
            validate_spec(scene.spec)
        elif scene.visual not in VISUALS:raise ValueError("Unsupported visual: "+scene.visual)
        if not 1<=len(scene.phrases)<=3 or any(not s.strip() or len(s)>120 for s in scene.phrases):raise ValueError("Invalid caption phrase")
    if not 25<=sum(len(p.split()) for s in lesson.scenes for p in s.phrases)<=90:raise ValueError("Invalid narration length")
    return lesson
def speak(text,path,voice,voice_dir=None,index=0):
    """Run local TTS only, or accept explicitly supplied local WAV stems."""
    if voice_dir:
        source=Path(voice_dir)/f"{index:02d}.wav"
        if not source.is_file():raise FileNotFoundError(source)
        call("ffmpeg","-v","error","-y","-i",source,"-ar",RATE,"-ac","1","-c:a","pcm_s16le",path)
        return "supplied local WAV"
    if voice=="kokoro":
        os.environ["HF_HUB_OFFLINE"]="1"; os.environ["TRANSFORMERS_OFFLINE"]="1"
        import numpy as np
        from kokoro import KPipeline
        if not hasattr(speak,"pipe"):speak.pipe=KPipeline(lang_code="a",repo_id="hexgrad/Kokoro-82M")
        chunks=[np.asarray(a,dtype=np.float32) for _,_,a in speak.pipe(text,voice=os.getenv("VM_KOKORO_VOICE","am_michael"),speed=1.05)]
        if not chunks:raise RuntimeError("Kokoro returned no speech")
        data=np.concatenate(chunks)
        if not np.isfinite(data).all() or np.max(np.abs(data))<.01:raise RuntimeError("Kokoro returned invalid speech")
        raw=path.with_suffix(".raw.wav")
        with wave.open(str(raw),"wb") as w:w.setparams((1,2,24000,0,"NONE",""));w.writeframes((np.clip(data,-1,1)*32767).astype("<i2").tobytes())
        call("ffmpeg","-v","error","-y","-i",raw,"-ar",RATE,"-ac","1","-c:a","pcm_s16le",path);raw.unlink()
        return "Kokoro local model (offline)"
    if voice!="flite":raise ValueError("Unknown voice")
    # Explicit local speech synthesis, no music and no network.
    txt=path.with_suffix(".txt");txt.write_text(text,encoding="utf-8")
    try:
        call("ffmpeg","-v","error","-y","-f","lavfi","-i",f"flite=textfile={txt.name}:voice=rms","-ar",RATE,"-ac","1","-af","atempo=1.04,highpass=f=85,lowpass=f=7200","-c:a","pcm_s16le",path.name,cwd=path.parent)
    finally:txt.unlink(missing_ok=True)
    return "FFmpeg Flite RMS local (baseline male synthetic voice)"
def phrase_data(path):
    import numpy as np
    with wave.open(str(path),"rb") as w:
        if (w.getframerate(),w.getnchannels(),w.getsampwidth())!=(RATE,1,2):raise ValueError("Invalid speech format")
        data=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").copy()
    if not len(data) or np.max(np.abs(data.astype(float)))<100:raise ValueError("Empty or quiet narration")
    voiced=np.flatnonzero(np.abs(data.astype(float))>max(60,np.max(np.abs(data.astype(float)))*.021))
    if not len(voiced):raise ValueError("Speech contains no signal")
    # Trim only leading/trailing silence and retain 80 ms margin.
    data=data[max(0,voiced[0]-3840):min(len(data),voiced[-1]+3840)]
    num=math.ceil(len(data)/SAMPLES_PER_FRAME)+2
    return data.tobytes()+b"\0"*(2*(num*SAMPLES_PER_FRAME-len(data))),num
def split_scene_captions(pcm, num_frames, phrases):
    """Keep a full-scene narration performance intact; only caption boundaries are estimated.
    Snap weighted text boundaries to a local low-energy frame when possible."""
    import numpy as np
    if len(pcm) != num_frames*SAMPLES_PER_FRAME*2 or not phrases:
        raise ValueError("Invalid contiguous scene narration")
    if len(phrases)==1:return [(phrases[0],num_frames,pcm)]
    samples=np.frombuffer(pcm,dtype="<i2").astype(np.float32).reshape(num_frames,SAMPLES_PER_FRAME)
    energy=np.sqrt(np.mean(samples*samples,axis=1))
    weights=[max(1,sum(max(2,len(w.strip(".,!?"))) for w in phrase.split())) for phrase in phrases]
    bounds=[0];cumulative=0
    for i,weight in enumerate(weights[:-1]):
        cumulative+=weight;target=round(num_frames*cumulative/sum(weights))
        lo=max(bounds[-1]+7,target-10);hi=min(num_frames-7*(len(phrases)-i-1),target+10)
        if lo>hi:raise ValueError("Scene too short for captions")
        boundary=min(range(lo,hi+1),key=lambda x:float(energy[min(num_frames-1,x)])+abs(x-target)*max(1,float(np.median(energy)))*.025)
        bounds.append(boundary)
    bounds.append(num_frames)
    width=SAMPLES_PER_FRAME*2
    return [(phrase,b-a,pcm[a*width:b*width]) for phrase,a,b in zip(phrases,bounds,bounds[1:])]

def srt_time(seconds):
    ms=round(seconds*1000);h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"
def qa(video,expected):
    pr=get_probe(video)
    v=next((s for s in pr["streams"] if s["codec_type"]=="video"),{})
    a=next((s for s in pr["streams"] if s["codec_type"]=="audio"),{})
    duration=float(pr["format"]["duration"])
    checks={"native_1080x1920":v.get("width")==W and v.get("height")==H,"fps_30":v.get("r_frame_rate")=="30/1",
      "h264_aac":v.get("codec_name")=="h264" and a.get("codec_name")=="aac","duration_matches_plan":abs(duration-expected)<.20,
      "shorts_duration":12<=duration<=60,"audio_present":bool(a),"video_decodes":False,"loudness_measured":False}
    call("ffmpeg","-v","error","-xerror","-i",video,"-map","0:v","-map","0:a","-f","null","-",capture_output=True);checks["video_decodes"]=True
    result=call("ffmpeg","-hide_banner","-i",video,"-af","ebur128=peak=true","-vn","-f","null","-",capture_output=True).stderr.decode(errors="replace")
    import re
    loud=re.findall(r"\bI:\s*(-?[\d.]+) LUFS",result);peak=re.findall(r"Peak:\s*(-?[\d.]+) dBFS",result)
    l=float(loud[-1]) if loud else None;pk=float(peak[-1]) if peak else None
    checks["loudness_measured"]=l is not None and -23<=l<=-11 and pk is not None and pk<=-.8
    return {"technical_pass":all(checks.values()),"checks":checks,"duration_seconds":duration,"lufs":l,"peak_dbfs":pk}
def produce(slug,output,voice="flite",voice_dir=None,hero=None,blender=False,state=None,lesson_override=None):
    lesson=validate_lesson(lesson_override or get_lesson(slug)); output=Path(output).absolute(); output.parent.mkdir(parents=True,exist_ok=True)
    report_path=output.with_suffix(".report.json")
    if output.exists() or report_path.exists():raise FileExistsError("Choose a fresh output path")
    started=time.monotonic()
    with tempfile.TemporaryDirectory(prefix="vm3-",dir=output.parent) as d:
        d=Path(d); asset=Path(hero).absolute() if hero else None
        if asset and not asset.is_file(): raise FileNotFoundError(asset)
        if blender and not asset and any(s.visual=="chip" for s in lesson.scenes):
            if not shutil.which("blender"):raise RuntimeError("Blender not available; omit --blender for procedural rasterizer")
            asset=d/"chip.png";call("blender","-b","-t","4","-P",ROOT/"vm_v3"/"blender_hero.py","--",asset)
            if not asset.is_file():raise RuntimeError("Blender render did not produce an image")
        phrases=[]; timeline=[]; count=0; provider=None
        for scene in lesson.scenes:
            st=[]
            if voice=="kokoro" and not voice_dir:
                p=d/f"scene-{count:02}.wav"
                provider=speak(" ".join(scene.phrases),p,voice,None,count)
                pcm,n=phrase_data(p);st=split_scene_captions(pcm,n,scene.phrases);count+=len(scene.phrases)
            else:
                for text in scene.phrases:
                    p=d/f"phrase-{count:02}.wav";provider=speak(text,p,voice,voice_dir,count)
                    pcm,n=phrase_data(p);st.append((text,n,pcm));count+=1
            phrases.append(st)
        frames=sum(n for s in phrases for _,n,_ in s)
        if not 12<=frames/FPS<=60:raise ValueError(f"Speech duration outside 12–60 s: {frames/FPS:.2f}")
        total=frames/FPS
        audio_path=d/"narration.wav"; total_pcm=b"".join(pcm for s in phrases for _,_,pcm in s)
        with wave.open(str(audio_path),"wb") as w:w.setparams((1,2,RATE,0,"NONE",""));w.writeframes(total_pcm)
        silent_video=d/"picture.mp4"
        cmd=["ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","pipe:0","-an","-c:v","libx264","-preset","veryfast","-crf","19","-threads","4","-pix_fmt","yuv420p",str(silent_video)]
        process=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE)
        offset=0;srt=[];subtitle_ix=0
        try:
            for scene,st in zip(lesson.scenes,phrases):
                nframes=sum(n for _,n,_ in st);scene_start=offset/FPS; local=0
                print(f"Rendering {scene.visual}: {nframes/FPS:.2f}s at native {W}x{H}",flush=True)
                for text,n,pcm in st:
                    srt.append(f"{subtitle_ix+1}\n{srt_time(offset/FPS)} --> {srt_time((offset+n)/FPS)}\n{text}\n");subtitle_ix+=1
                    for i in range(n):
                        im=render(scene,lesson.category,text,local/FPS,nframes/FPS,offset/FPS,total,str(asset) if asset else None)
                        process.stdin.write(im.tobytes());local+=1;offset+=1
                timeline.append({"visual":scene.visual,"start":scene_start,"end":offset/FPS,"caption_phrases":list(scene.phrases),"source":"local procedural code","note":scene.note})
            process.stdin.close();errs=process.stderr.read();rc=process.wait()
            if rc:raise RuntimeError(errs.decode(errors="replace"))
        finally:
            if process.poll() is None:process.kill();process.wait()
        pending=d/"final.mp4"
        call("ffmpeg","-v","error","-y","-i",silent_video,"-i",audio_path,"-af","loudnorm=I=-16:TP=-1.5:LRA=7","-c:v","copy","-c:a","aac","-b:a","160k","-ar",RATE,"-movflags","+faststart",pending)
        quality=qa(pending,total)
        report={"version":"3.0-procedural","lesson":slug,"topic":lesson.title,"category":lesson.category,"evidence_urls":lesson.sources,"scene_plan":[asdict(s) for s in lesson.scenes],
          "visual_api_calls":0,"local_hero_supplied":bool(hero),"hero_sha256":checksum(asset) if asset else None,"asset_provenance":"rendered by bundled Blender script" if asset and not hero else "local file supplied by operator; provenance not automatically verified" if hero else "all procedural pixels","visual_generation":"Blender offline hero + native pixel renderer" if asset and not hero else "Local pixel renderer + supplied local hero" if hero else "Native local pixel renderer",
          "voice":provider,"music":"none","caption_timing":"continuous scene voice; estimated phrase cues near low-energy boundaries" if voice=="kokoro" and not voice_dir else "phrase-level, aligned to actual local narration samples","technical_pass":quality["technical_pass"],
          "quality":quality,"visuals":timeline,"editorial_review":"manual review required before publishing","publish":False,"video_sha256":checksum(pending),"render_seconds":round(time.monotonic()-started,1)}
        write_json(report_path,report)
        if not quality["technical_pass"]:raise RuntimeError("QC failure; inspect report")
        pending.replace(output);output.with_suffix(".srt").write_text("\n".join(srt),encoding="utf-8")
        print(json.dumps({"output":str(output),"report":str(report_path),"quality":quality},indent=2),flush=True)
        return report
def main():
    p=argparse.ArgumentParser(description="Archived offline fixed-lesson engine")
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--lesson",choices=list(CATALOG));g.add_argument("--list",action="store_true")
    p.add_argument("--output",type=Path,default=Path("output/visionary-v3.mp4"))
    p.add_argument("--voice",choices=["flite","kokoro"],default="flite")
    p.add_argument("--voice-dir",type=Path);p.add_argument("--hero",type=Path);p.add_argument("--blender",action="store_true")
    a=p.parse_args()
    if a.list:
        print("\n".join(f"{k}: {v.title}" for k,v in CATALOG.items()));return
    produce(a.lesson,a.output,a.voice,a.voice_dir,a.hero,a.blender)
if __name__=="__main__":main()
