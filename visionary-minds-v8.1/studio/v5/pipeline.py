"""V5 production: continuous speech, mixed visual route, one presenter per video,
objective media QA, local-only output and separate editorial review."""
from __future__ import annotations
import hashlib,json,math,shutil,tempfile,datetime
from pathlib import Path
from PIL import Image
from studio.core import FORMATS,FPS,media,probe,sha,write_json,local_file
from studio.editor import encode_scene,subtitle_files,check
from studio.graphics import render as draw_graphic,font,wrap
from studio.v9.sound import mix
from .spec import validate
from .config import require_ready,require_rights
from .engines import Engines
from .alignment import normalize,align,cues,audio_seconds
from .quality import photo_check,video_check,review_checklist
def resolve(root,raw,name):
    return local_file(Path(root),raw,name)
def needs(plan,cfg,provided_audio=False,estimated=False):
    model=set();routes={x["route"] for x in plan["shots"]};p=plan["presenter"]
    if not provided_audio:model.add("kokoro")
    if not estimated:model.add("asr")
    if "photo" in routes or (plan.get("visual_profile")=="cinematic" and plan.get("background_policy")=="local_neural" and any(x["route"] in ("diagram","chart","comparison","timeline","text") and not x.get("background") for x in plan["shots"])):model.add(cfg.get("image_backend","flux"))
    if "motion" in routes:
        model.add("wan")
        # Explicit reference images are optional; Wan also supports direct text-to-video.
    if "presenter" in routes:
        b=cfg["presenter_backend"]
        if b in ("sadtalker","sadtalker+musetalk"):
            model.add("sadtalker")
            if not p["portrait"]:model.add(cfg.get("image_backend","flux"))
        if b in ("musetalk","sadtalker+musetalk"):model.add("musetalk")
    return sorted(model)
def prepare_presenter(plan,root,out,cfg,engines=None,preview=True):
    p=plan["presenter"];backend=cfg["presenter_backend"];out=Path(out);out.mkdir(parents=True,exist_ok=True)
    model=engines or Engines(cfg)
    portrait=driver=None;info={}
    if backend=="musetalk":
        if not p["driving_video"]:raise ValueError("MuseTalk-only requires a permitted driving video")
        driver=resolve(root,p["driving_video"],"presenter driving video")
        identity=driver;source="operator-provided driving video";info["driving_video_sha256"]=sha(driver)
    else:
        if p["portrait"]:
            identity=resolve(root,p["portrait"],"presenter portrait");source="operator-provided portrait"
        else:
            if not preview:raise RuntimeError("Production requires a reviewed, fixed presenter portrait. Run prepare-presenter and approve its SHA-256 in project JSON.")
            identity=out/"presenter.png"
            if not p["portrait_prompt"]:raise ValueError("Synthetic presenter prompt required")
            if identity.exists():raise FileExistsError(identity)
            model.image(p["portrait_prompt"],identity,900,1600,7052026);source=f"local {cfg.get('image_backend','flux')} synthetic adult portrait"
        # Sanitize local file to a consistent raster (no actual photograph manipulation beyond conversion).
        photo_check(identity)
        portrait=out/"presenter-reference.png"
        with Image.open(identity) as im:im.convert("RGB").save(portrait)
        info["portrait_path"]=portrait.name
    h=sha(identity)
    if p["approved_sha256"] and h!=p["approved_sha256"]:raise RuntimeError("Presenter identity hash differs from approved asset")
    if not preview and p["approved_sha256"]!=h:raise RuntimeError("Production requires approved_sha256 matching the source identity; review and approve the portrait or driving video")
    info.update(identity_sha256=h,identity_input=str(identity.name),source=source,rights=p["rights"] or "synthetic fictional adult, visual review required",approved=bool(p["approved_sha256"]==h),backend=backend)
    write_json(out/"presenter-identity.json",info);return portrait,driver,info
def encode_video(source,dest,w,h,frames,start=0):
    # No freeze-frame extension, no silent fallback. Trim and fit the source as authored.
    vf=f"scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,crop={w}:{h},setsar=1,fps={FPS}"
    media(["-y","-ss",f"{start:.9f}","-i",source,"-vf",vf,"-an","-frames:v",str(frames),"-c:v","libx264","-preset","veryfast","-crf","19","-threads","3","-pix_fmt","yuv420p",dest])
def shot_prompt(s,image_backend=None):
    if image_backend=="sd15":return f"{s['prompt']}. {s['camera']}."
    return f"{s['prompt']}. Camera direction: {s['camera']}. Real-world photographic realism, natural physics and material texture, coherent lighting, no artificial plastic appearance, no captions, no watermark."
def render(plan,root,output,cfg,provided_audio=None,estimated_timing=False,preview=False,keep_assets=True,progress=print,engines=None,edition=8,footage_audit=None,remotion_brand=False):
    plan=validate(plan);root=Path(root).resolve();output=Path(output).resolve();output.parent.mkdir(parents=True,exist_ok=True)
    if output.suffix.lower()!=".mp4":raise ValueError("Output must end with .mp4")
    paths=[output,output.with_suffix(".report.json"),output.with_suffix(".srt"),output.with_suffix(".words.json"),output.with_suffix(".assets"),output.with_suffix(".plan.json")]
    if any(p.exists() for p in paths):raise FileExistsError("Choose fresh output basename")
    if estimated_timing and not preview:raise ValueError("Estimated timing is allowed only in explicit preview mode")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):raise RuntimeError("Install FFmpeg and ffprobe")
    progress("Preflight: local tools, model weights and asset permissions")
    model=engines or Engines(cfg,progress)
    if engines is None:
        for k in needs(plan,cfg,provided_audio is not None,estimated_timing):require_ready(cfg,k)
    w,h=FORMATS[plan["format"]]
    if preview:w//=2;h//=2
    with tempfile.TemporaryDirectory(prefix="vm5-",dir=output.parent) as td:
        d=Path(td);assets=d/"assets";assets.mkdir();src_master=d/"source.wav";audio=d/"narration.wav"
        spoken="\n\n".join(s["narration"] for s in plan["shots"])
        if provided_audio:
            source=Path(provided_audio).resolve()
            if not source.is_file():raise FileNotFoundError(source)
            voice_provenance="operator-provided continuous local recording"
        else:
            source=model.voice(spoken,src_master);voice_provenance="local Kokoro neural synthetic narration"
        duration=normalize(source,audio)
        actual=[] if estimated_timing else model.transcribe(audio)
        timing,tokens,alignment=align(plan["shots"],actual,duration,float(cfg["quality"]["min_asr_coverage"]),estimated_timing)
        total=alignment["total_frames"]/FPS
        for s,t in zip(plan["shots"],timing):
            secs=t["end"]-t["start"]
            if s["route"]=="motion" and secs>float(cfg["wan"]["max_seconds"])+.01:raise ValueError(f"{s['id']} needs {secs:.2f}s of motion; split narration into shorter shots for Wan or explicitly choose another route")
            if secs>float(cfg["quality"]["max_shot_seconds"]) and s["route"]!="presenter":raise ValueError(f"{s['id']} is too long; split it to keep pacing natural")
        presenter_info=None;master=None;master_metrics=None
        if any(s["route"]=="presenter" for s in plan["shots"]):
            progress("Preparing one consistent presenter identity for the entire film")
            portrait,driver,presenter_info=prepare_presenter(plan,root,assets,cfg,model,preview)
            if driver:video_check(driver,total,need_motion=True,cfg=cfg["quality"])
            master=assets/"presenter-master.mp4";model.presenter(portrait,driver,audio,master)
            master_metrics=video_check(master,total,need_motion=True,cfg=cfg["quality"])
            # A short output is not stretched to pretend it speaks the full script.
        segments=[];rows=[]
        for i,(s,t) in enumerate(zip(plan["shots"],timing),1):
            route=s["route"];n=t["frames"];secs=n/FPS;start=0;kind="video";retries=[];bg=None;motion_used=None;bg_provenance=None
            progress(f"Shot {i}/{len(timing)}: {s['id']} — {route}")
            if route=="presenter":
                src=master;start=t["start"];metrics=video_check(src,secs,start,True,cfg["quality"]);origin="one continuous local neural presenter clip"
            elif route in ("asset_image","asset_video"):
                src=resolve(root,s["asset"],s["id"]+" media")
                if route=="asset_image":
                    metrics=photo_check(src);kind="still"
                    # Convert a permitted image to an ordinary RGB raster before FFmpeg.
                    converted=assets/(s["id"]+".png")
                    with Image.open(src) as im:im.convert("RGB").save(converted)
                    src=converted
                else:metrics=video_check(src,secs,need_motion=False,cfg=cfg["quality"])
                origin="operator-provided local asset; rights declaration in plan"
            elif route in ("diagram","chart","text","comparison","timeline"):
                src=assets/(s["id"]+".png");kind="animated_graphic";origin="local original animated graphic from storyboard data; not photorealistic footage"
            elif route in ("photo","motion"):
                ext=".png" if route=="photo" else ".mp4"
                src=assets/(s["id"]+ext);prompt=shot_prompt(s,cfg.get("image_backend") if route=="photo" else None);reference=resolve(root,s["reference"],"reference image") if s["reference"] else None
                if reference and route=="photo":raise ValueError("Text-to-image route does not support reference conditioning; use motion I2V or import approved image")
                # Retry only when technical image/motion QA fails, with recorded seeds. Never silently change route.
                for attempt in range(2):
                    seed=s["seed"]+attempt
                    if src.exists():src.unlink()
                    try:
                        if route=="photo":model.image(prompt,src,w,h,seed)
                        else:model.motion(prompt,reference,src,w,h,secs,seed)
                        metrics=photo_check(src) if route=="photo" else video_check(src,secs,need_motion=True,cfg=cfg["quality"])
                        retries.append({"seed":seed,"result":"technical QA pass"});break
                    except (RuntimeError,ValueError) as e:
                        retries.append({"seed":seed,"result":str(e)})
                        if attempt:raise RuntimeError(f"{s['id']} failed technical QA after two attempts: {retries}") from e
                        progress(f"QA retry for {s['id']} with new seed (same visual route)")
                kind="still" if route=="photo" else "video"
                origin=f"local {cfg.get('image_backend','flux')}-generated photographic-style image" if route=="photo" else "local Wan2.2 neural motion clip"
            else:raise ValueError("Unsupported route")
            clip=d/f"shot{i:03}.mp4"
            if kind=="video":encode_video(src,clip,w,h,n,start)
            elif kind=="animated_graphic":
                if plan["visual_profile"]=="cinematic":
                    from .cinematic import animate
                    if s["background"]:
                        bg=resolve(root,s["background"],s["id"]+" context plate");photo_check(bg);bg_provenance=s["background_rights"]
                    elif plan.get("background_policy")=="local_neural":
                        from .cinematic import background_prompt
                        progress(s["id"]+" — generating local synthetic context image")
                        bg=assets/(s["id"]+"-context.png")
                        for attempt in range(3):
                            try:model.image(background_prompt(plan,s),bg,w,h,(s["seed"]+701+attempt)%2**31);break
                            except RuntimeError:
                                if attempt==2:raise
                        photo_check(bg);bg_provenance="Local "+cfg.get("image_backend","flux")+" synthetic photographic-style context, editorial review required"
                    animate(plan,s,src,clip,w,h,n,bg);motion_used="native 30fps graphic animation"
                    origin="local cinematic animated graphic with contextual image" if bg else "local cinematic animated explanatory graphic; procedural material background"
                else:
                    from .visuals import animate
                    animate(plan,s,src,clip,w,h,n)
                metrics=photo_check(src)
            elif kind=="still" and plan["visual_profile"]=="cinematic":
                from .cinematic import encode_still,camera_motion
                motion_used=camera_motion(s);encode_still(src,clip,w,h,n,motion_used)
            else:encode_scene(src,kind,clip,w,h,n)
            # Verify scene encode exactly meets frame schedule, within one frame of container rounding.
            pp=probe(clip);encoded=float(pp["format"]["duration"])
            if abs(encoded-secs)>1/FPS+.015:raise RuntimeError(f"{s['id']} encoded length mismatch; no silent extension")
            segments.append(clip)
            rows.append({"id":s["id"],"route":route,"visual_intent":s["visual_intent"],"rationale":s["rationale"],"start":t["start"],"end":t["end"],"duration":secs,"source":origin,"rights":s["rights"],"background_sha256":sha(bg) if bg else None,"background_rights":bg_provenance if bg else None,"motion_style":motion_used,"source_metrics":metrics,"attempts":retries,"identity_sha256":presenter_info["identity_sha256"] if route=="presenter" else None})
        model.release_image()
        manifest=d/"clips.txt";manifest.write_text("".join(f"file '{p.name}'\n" for p in segments),encoding="utf-8")
        picture=d/"picture.mp4";media(["-y","-f","concat","-safe","1","-i",manifest,"-c","copy",picture],cwd=d)
        captions=[]
        for a,b,text in cues(tokens,timing):
            # Limit caption line width using exact output font metrics.
            lines=wrap(text,font(round(min(w,h)*.047)),round(w*.80));captions.append((a,b,"\n".join(lines)))
        subtitle_files(captions,d/"captions.srt",d/"captions.ass",w,h)
        if edition==9:
            from studio.v9.brand import branded_ass
            branded_ass(d/"captions.ass",captions,rows,w,h,include_brand=not remotion_brand,tokens=tokens,shots=plan["shots"])
        grade="eq=contrast=1.06:saturation=1.10,unsharp=5:5:0.4"
        brand_inputs=[];video_filter=["-map","0:v","-map","1:a","-vf",grade+",ass=captions.ass"]
        if remotion_brand:
            if edition!=9 or (w,h)!=(1080,1920):raise ValueError("Remotion brand needs full V9 Shorts format")
            from studio.v9.remotion_bridge import render_overlay
            overlay=render_overlay(Path(__file__).resolve().parents[1]/"v9/remotion",alignment["total_frames"],d/"brand.mov")
            brand_inputs=["-i",overlay]
            video_filter=["-filter_complex","[0:v]"+grade+"[g];[g][2:v]overlay=shortest=1,ass=captions.ass[v]","-map","[v]","-map","1:a"]
        progress("Mixing sound and muxing actual-timed subtitles")
        mixed=d/"mix.wav";music=mix(audio,mixed,[t["start"] for t in timing[1:]],total,plan["title"])
        final=d/"final.mp4";media(["-y","-i",picture,"-i",mixed,*brand_inputs,*video_filter,"-af","apad","-t",f"{total:.9f}","-c:v","libx264","-preset","medium","-crf","18","-threads","3","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart",final],cwd=d)
        q=check(final,w,h,total,True)
        if not q["passed"]:raise RuntimeError(f"Final technical QA failed: {q}")
        report={"studio":"V8.0","title":plan["title"],"format":plan["format"],"visual_profile":plan["visual_profile"],"background_policy":plan["background_policy"],"preview":preview,"resolution":[w,h],"fps":FPS,"voice":voice_provenance,"audio_sha256":sha(source),"alignment":alignment,"timeline":rows,"presenter":presenter_info,"presenter_master_metrics":master_metrics,"qa":q,"sha256":sha(final),"review_status":"PENDING_HUMAN_REVIEW","review_checklist":review_checklist(),"network":"Local file paths and offline mode; third-party executables require independently verified OS network isolation","photorealism":"A visual objective, not certified by technical metrics","model_inference":needs(plan,cfg,provided_audio is not None,estimated_timing),"injected_test_backend":engines is not None,"published":False,"music":music or "none"}
        if edition==9:
            from studio.v9.editorial import analyze
            report.update(studio="V9.0",v9={"footage":footage_audit or [],"final_pixel_metrics":analyze(final),"branding":"Remotion alpha + ASS / FFmpeg" if remotion_brand else "native ASS / FFmpeg","semantic_model":"local CLIP if configured; otherwise tag relevance"})
        shutil.copyfile(final,output);shutil.copyfile(d/"captions.srt",output.with_suffix(".srt"))
        write_json(output.with_suffix(".report.json"),report);write_json(output.with_suffix(".words.json"),tokens);write_json(output.with_suffix(".plan.json"),plan)
        if keep_assets:shutil.copytree(assets,output.with_suffix(".assets"))
        progress(f"Finished: {output}")
        return report
def approve(video,review_file):
    """Record human review only, never publish or pretend QA is aesthetic proof."""
    from studio.core import read_json
    video=Path(video).resolve();r=read_json(video.with_suffix(".report.json"));u=read_json(review_file)
    if sha(video)!=r["sha256"]:raise RuntimeError("Video has changed since technical QA")
    if r.get("injected_test_backend"):raise RuntimeError("A test-double render cannot receive production approval")
    if r.get("preview") or r["alignment"]["method"]=="estimated-preview":raise RuntimeError("Preview/estimated export cannot receive production approval")
    if not r["qa"]["passed"]:raise RuntimeError("Video failed technical QA")
    if not isinstance(u.get("reviewer"),str) or not u["reviewer"].strip():raise ValueError("Reviewer name required")
    required={c["id"] for c in r["review_checklist"]}
    if set(u.get("checks",{}))!=required or any(x is not True for x in u["checks"].values()):raise ValueError("Every human review item must be explicitly true")
    if u.get("video_sha256")!=r["sha256"]:raise ValueError("Human review must identify exact video SHA-256")
    dest=video.with_suffix(".approval.json")
    if dest.exists():raise FileExistsError(dest)
    write_json(dest,{"video_sha256":r["sha256"],"reviewer":u["reviewer"],"checks":u["checks"],"time_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"status":"APPROVED_BY_NAMED_HUMAN","published":False})
    return dest
