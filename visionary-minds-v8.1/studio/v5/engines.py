"""Native local inference bridges; each third-party heavyweight engine must be installed.
Never contacts hosted inference services; child programs must be independently network-isolated.
"""
from __future__ import annotations
import gc,math,json,os,tempfile,shutil,subprocess,wave,re
from pathlib import Path
from PIL import Image,ImageOps,ImageFilter
import numpy as np
from studio.core import run,media,probe,sha,offline_env,local_file
from studio.models import set_offline
from .config import require_ready,require_rights,kokoro_model_dir
NEGATIVE="blurry, low quality, jpeg artifacts, deformed, extra fingers, bad anatomy, text, letters, watermark, logo, cartoon, oversaturated"
class Engines:
    def __init__(self,cfg,progress=print):self.cfg=cfg;self.progress=progress;self.flux_pipe=None
    def image(self,prompt,dest,width,height,seed):
        if self.cfg.get("image_backend")=="sd15":return self.sd_image(prompt,dest,width,height,seed)
        require_ready(self.cfg,"flux");set_offline()
        import torch
        from diffusers import FluxPipeline
        f=self.cfg["flux"];device=self.cfg["device"]
        if self.flux_pipe is None:
            self.progress("Loading local FLUX.1-schnell checkpoint")
            dtype=torch.bfloat16 if device=="cuda" else torch.float32
            self.flux_pipe=FluxPipeline.from_pretrained(f["path"],local_files_only=True,torch_dtype=dtype,trust_remote_code=False)
            if device=="cuda" and f.get("offload"):self.flux_pipe.enable_model_cpu_offload()
            else:self.flux_pipe.to(device)
        edge=int(f.get("long_edge",1024))
        if not 512<=edge<=2048:raise ValueError("FLUX long_edge must be 512–2048")
        scale=edge/max(width,height);iw=max(256,round(width*scale/16)*16);ih=max(256,round(height*scale/16)*16)
        result=self.flux_pipe(prompt=prompt,width=iw,height=ih,num_inference_steps=int(f["steps"]),guidance_scale=0.0,max_sequence_length=256,generator=torch.Generator(device="cpu").manual_seed(seed)).images[0]
        result.convert("RGB").save(dest);return Path(dest)
    def sd_image(self,prompt,dest,width,height,seed):
        require_ready(self.cfg,"sd15");set_offline()
        import torch
        from diffusers import StableDiffusionPipeline, LCMScheduler, DPMSolverMultistepScheduler
        c=self.cfg["sd15"];device=self.cfg["device"]
        if self.flux_pipe is None:
            self.progress("Loading local Stable Diffusion 1.5: "+c.get("scheduler","lcm"))
            dtype=torch.float16 if device=="cuda" else torch.float32
            if device=="cpu":torch.set_num_threads(max(1,min(int(c.get("threads",6)),os.cpu_count() or 1)))
            self.flux_pipe=StableDiffusionPipeline.from_pretrained(c["path"],variant="fp16",torch_dtype=dtype,local_files_only=True,use_safetensors=True)
            if c.get("scheduler","lcm")=="dpm":
                self.flux_pipe.scheduler=DPMSolverMultistepScheduler.from_config(self.flux_pipe.scheduler.config)
            else:
                self.flux_pipe.scheduler=LCMScheduler.from_config(self.flux_pipe.scheduler.config)
                self.flux_pipe.load_lora_weights(str(Path(c["lora"]).parent),weight_name=Path(c["lora"]).name,local_files_only=True)
                self.flux_pipe.fuse_lora()
            self.flux_pipe.to(device)
            self.flux_pipe.enable_attention_slicing("auto")
        edge=int(c.get("long_edge",512))
        if not 320<=edge<=768:raise ValueError("SD 1.5 long edge must be 320 to 768")
        floor=int(c.get("min_edge",256))
        scale=edge/max(width,height);iw=max(floor,round(width*scale/8)*8);ih=max(floor,round(height*scale/8)*8)
        token_count=len(self.flux_pipe.tokenizer(prompt,truncation=False)["input_ids"])
        if token_count>self.flux_pipe.tokenizer.model_max_length:
            self.progress("SD1.5 prompt exceeds the CLIP token limit; trailing prompt text will be truncated. Shorten it for more exact control.")
        with torch.inference_mode():
            result=self.flux_pipe(prompt=prompt,negative_prompt=c.get("negative_prompt",NEGATIVE),width=iw,height=ih,num_inference_steps=int(c.get("steps",6)),
                guidance_scale=float(c.get("guidance",1)),generator=torch.Generator(device="cpu").manual_seed(seed))
        if result.nsfw_content_detected and result.nsfw_content_detected[0]:raise RuntimeError("Local image safety checker rejected this generation")
        # Deliver at output size: Lanczos plus mild sharpening (adds no real detail).
        picture=ImageOps.fit(result.images[0].convert("RGB"),(width,height),Image.Resampling.LANCZOS)
        picture.filter(ImageFilter.UnsharpMask(radius=1.6,percent=70,threshold=3)).save(dest);return Path(dest)
    def release_image(self):
        if self.flux_pipe is not None:
            del self.flux_pipe;self.flux_pipe=None;gc.collect()
            try:
                import torch
                if torch.cuda.is_available():torch.cuda.empty_cache()
            except ImportError:pass
    def voice(self,text,dest):
        require_ready(self.cfg,"kokoro");set_offline()
        from kokoro import KPipeline,KModel
        c=self.cfg["kokoro"];self.progress("Synthesizing continuous narration with local Kokoro")
        voice=c["voice"]
        local_dir=kokoro_model_dir(self.cfg)
        if local_dir:
            import torch
            path=local_dir
            torch.set_num_threads(max(1,min(6,os.cpu_count() or 1)))
            model=KModel(repo_id="hexgrad/Kokoro-82M",config=str(path/"config.json"),model=str(path/"kokoro-v1_0.pth")).to("cpu").eval()
            voice=torch.load(path/"voices"/(voice+".pt"),weights_only=True,map_location="cpu")
            if c.get("phonemizer","espeak")=="espeak":
                # Explicit local phonemization, NOT an eSpeak voice. Kokoro's
                # KModel generates every waveform sample. Avoid spaCy's auto-download.
                from misaki.espeak import EspeakG2P
                language={"a":"en-us","b":"en-gb"}.get(c["lang"])
                if not language:raise ValueError("Explicit CPU phonemizer supports English a/b")
                g2p=EspeakG2P(language=language)
                chunks=[]
                def speak(line):
                    ps,_=g2p(line)
                    ps=ps.replace("ɚ","əɹ").replace("ɾ","T").replace("ʔ","t").replace("ː","")
                    ps="".join(ch for ch in ps if ch in model.vocab)
                    if not ps:raise ValueError("Phonemizer returned no Kokoro tokens")
                    if len(ps)>400:
                        words=line.split()
                        if len(words)<2:raise ValueError("Oversized phoneme token")
                        mid=len(words)//2;speak(" ".join(words[:mid]));speak(" ".join(words[mid:]));return
                    with torch.inference_mode():
                        chunk=model(ps,voice[len(ps)-1],speed=float(c["speed"]))
                    chunks.append(np.asarray(chunk,dtype=np.float32).reshape(-1))
                for sentence in re.split(r"(?<=[.!?])\s+|\n+",text.strip()):
                    if sentence.strip():speak(sentence.strip())
                pipe=None
            else:
                import spacy
                if c["lang"] in ("a","b") and not spacy.util.is_package("en_core_web_sm"):raise RuntimeError("Local spaCy model not installed. Select explicit espeak phonemization or install the required local model during setup.")
                pipe=KPipeline(lang_code=c["lang"],repo_id="hexgrad/Kokoro-82M",model=model,device="cpu")
        else:
            raise RuntimeError("No verified local Kokoro model directory")
        if pipe is not None:chunks=[np.asarray(audio,dtype=np.float32).reshape(-1) for _,_,audio in pipe(text,voice=voice,speed=float(c["speed"]))]
        if not chunks:raise RuntimeError("Kokoro did not return audio; cache the model and selected voice")
        x=np.concatenate(chunks)
        if not np.isfinite(x).all() or np.max(np.abs(x))<.001:raise RuntimeError("Invalid synthesized narration")
        with wave.open(str(dest),"wb") as f:
            f.setparams((1,2,24000,0,"NONE",""));f.writeframes((np.clip(x,-1,1)*32767).astype("<i2").tobytes())
        del pipe;gc.collect();return Path(dest)
    def transcribe(self,source):
        require_ready(self.cfg,"asr");set_offline()
        from faster_whisper import WhisperModel
        a=self.cfg["asr"];self.progress("Finding actual spoken word timings with local Whisper")
        m=WhisperModel(a["path"],device=a["device"],compute_type=a["compute_type"],local_files_only=True,cpu_threads=int(a.get("threads",min(6,os.cpu_count() or 1))))
        # Decode through the studio's restricted FFmpeg protocols; passing PCM
        # directly avoids PyAV ABI changes and prevents remote media access.
        pcm=media(["-i",Path(source).resolve(),"-vn","-ac","1","-ar","16000","-f","f32le","pipe:1"],capture_output=True).stdout
        samples=np.frombuffer(pcm,dtype="<f4").copy()
        if not samples.size or not np.isfinite(samples).all():raise RuntimeError("Invalid decoded audio samples")
        segments,_=m.transcribe(samples,language=a["language"],word_timestamps=True,beam_size=5,vad_filter=False)
        words=[]
        for seg in segments:
            for w in seg.words or []:words.append({"word":w.word.strip(),"start":float(w.start),"end":float(w.end),"probability":float(w.probability)})
        del m;gc.collect();return words
    def _commands(self,args,cwd):
        # argv, not shell; caller must have reviewed installed code and checkpoints.
        self.release_image()
        run(args,cwd=cwd)
    def sadtalker(self,portrait,audio,dest):
        require_ready(self.cfg,"sadtalker");c=self.cfg["sadtalker"]
        self.progress("Animating approved portrait using locally installed SadTalker")
        with tempfile.TemporaryDirectory(prefix="vm5-st-") as tmp:
            args=[c["python"],str(Path(c["repo"])/"inference.py"),"--driven_audio",str(Path(audio).resolve()),"--source_image",str(Path(portrait).resolve()),"--checkpoint_dir",c["checkpoints"],"--result_dir",tmp,"--size",str(c["size"]),"--preprocess",c.get("preprocess","full"),"--batch_size",str(c.get("batch_size",1))]
            if c.get("still"):args.append("--still")
            if self.cfg["device"]=="cpu":args.append("--cpu")
            self._commands(args,c["repo"])
            files=list(Path(tmp).glob("*.mp4"))
            if len(files)!=1:raise RuntimeError(f"SadTalker produced {len(files)} final videos; expected exactly one. Check installed version and weights.")
            shutil.copyfile(files[0],dest)
        return Path(dest)
    def musetalk(self,driver,audio,dest):
        require_ready(self.cfg,"musetalk");c=self.cfg["musetalk"];self.progress("Refining lip region with locally installed MuseTalk 1.5")
        with tempfile.TemporaryDirectory(prefix="vm5-mt-") as tmp:
            tmp=Path(tmp);outputs=tmp/"results";outputs.mkdir()
            # JSON is a valid YAML subset; this prevents unquoted paths breaking the config.
            task=tmp/"task.json";task.write_text(json.dumps({"presenter":{"video_path":str(Path(driver).resolve()),"audio_path":str(Path(audio).resolve()),"result_name":"vm5-presenter.mp4"}}),encoding="utf-8")
            args=[c["python"],"-m","scripts.inference","--inference_config",task,"--result_dir",outputs,"--unet_model_path",c["unet"],"--unet_config",c["unet_config"],"--whisper_dir",c["whisper"],"--vae_type",c["vae_type"],"--version","v15","--fps","25"]
            # Expert flags are operator-controlled config only and cannot be generated by a plan.
            extra=c.get("extra_args",[])
            if not isinstance(extra,list) or not all(isinstance(x,str) for x in extra):raise ValueError("MuseTalk extra_args must be an argv array")
            self._commands([*args,*extra],c["repo"])
            files=list(outputs.rglob("vm5-presenter.mp4"))
            if not files:files=[p for p in outputs.rglob("*.mp4") if p.is_file()]
            if len(files)!=1:raise RuntimeError("MuseTalk did not return exactly one final MP4. Verify bridge against your pinned repo revision.")
            shutil.copyfile(files[0],dest)
        return Path(dest)
    def presenter(self,portrait,driver,audio,dest):
        backend=self.cfg["presenter_backend"]
        if backend=="musetalk":
            if not driver:raise ValueError("MuseTalk-only mode requires a consented driving clip covering the complete narration")
            return self.musetalk(driver,audio,dest)
        if not portrait:raise ValueError("SadTalker requires an approved portrait")
        if backend=="sadtalker":return self.sadtalker(portrait,audio,dest)
        intermediate=Path(dest).with_name("sadtalker-driver.mp4");self.sadtalker(portrait,audio,intermediate)
        return self.musetalk(intermediate,audio,dest)
    def motion(self,prompt,reference,dest,width,height,seconds,seed):
        require_ready(self.cfg,"wan");c=self.cfg["wan"]
        if self.cfg["device"]!="cuda":raise RuntimeError("Wan TI2V-5B bridge requires configured CUDA")
        if seconds>float(c["max_seconds"])+.01:raise ValueError("Motion shot exceeds configured Wan shot length; split the narration or use another explicit visual route")
        fps=int(c["fps"]);frames=4*math.ceil(max(1,seconds*fps-1)/4)+1
        size=c["size_portrait"] if height>width else c["size_landscape"]
        if size not in ("704*1280","1280*704"):raise ValueError("Use a supported TI2V-5B size")
        args=[c["python"],str(Path(c["repo"])/"generate.py"),"--task","ti2v-5B","--size",size,"--ckpt_dir",c["weights"],"--offload_model","True","--convert_model_dtype","--t5_cpu","--frame_num",str(frames),"--base_seed",str(seed),"--save_file",str(Path(dest).resolve()),"--prompt",prompt]
        if reference:args.extend(["--image",str(Path(reference).resolve())])
        self.progress("Rendering original moving shot on local Wan2.2 model")
        self._commands(args,c["repo"])
        if not Path(dest).is_file():raise RuntimeError("Wan did not produce a video; inspect local inference logs")
        return Path(dest)
