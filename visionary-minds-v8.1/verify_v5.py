"""Run actual local inference smoke tests after model setup, producing evidence."""
import argparse, json, os, sys, time
from pathlib import Path

ROOT=Path(__file__).resolve().parent
os.environ.update(HF_HOME=str(ROOT/"models/hf-cache"),HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",
                  HF_DATASETS_OFFLINE="1",HF_HUB_DISABLE_IMPLICIT_TOKEN="1",HF_HUB_DISABLE_TELEMETRY="1")
for key in list(os.environ):
    if key.upper().endswith("_API_KEY") or key in ("HF_TOKEN","HUGGING_FACE_HUB_TOKEN"):
        os.environ.pop(key,None)
from studio.v5.config import load
from studio.v5.engines import Engines
from studio.v5.evidence import config_fingerprint,checkpoint_fingerprint
from studio.core import probe
from setup_v5 import atomic_json

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile",choices=["core","cpu-visual","cpu-presenter","portrait","full"],default=None)
    p.add_argument("--config",default=str(ROOT/"config.v5.generated.json"))
    a=p.parse_args()
    statepath=ROOT/"models/setup-state.json"
    state=json.loads(statepath.read_text()) if statepath.is_file() else {}
    profile=a.profile or state.get("profile","full")
    cfg=load(a.config)
    out=ROOT/"verification"/time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True,exist_ok=False)
    rows={}
    report={"profile":profile,"config_sha256":config_fingerprint(cfg),"actual_local_inference":True,"offline_library_flags":True,
            "note":"Disable internet at OS level for independent network isolation. This smoke test checks execution, not photorealism or production quality.","tests":rows}
    e=Engines(cfg)
    def check(name, fn, requires=()):
        if any(rows.get(k,{}).get("status")!="passed" for k in requires):
            rows[name]={"status":"blocked","reason":"Prerequisite failed"}
        else:
            started=time.time()
            try:
                extra=fn()
                rows[name]={"status":"passed","seconds":round(time.time()-started,2),"result":extra}
            except Exception as exc:
                rows[name]={"status":"failed","error":f"{type(exc).__name__}: {exc}"}
        rows[name]["checkpoint_fingerprint"]=checkpoint_fingerprint(cfg,name)
        atomic_json(out/"report.json",report)
        print(name,rows[name],flush=True)
    def voice():
        target=out/"male-narration.wav"
        e.voice("Welcome to Visionary Minds. This is a local video studio test.",target)
        meta=probe(target)
        assert float(meta["format"]["duration"])>1
        return {"path":str(target),"duration":meta["format"]["duration"]}
    def asr():
        words=e.transcribe(out/"male-narration.wav")
        assert len(words)>=4,"Too few recognized words"
        atomic_json(out/"word-timing.json",words)
        return {"recognized_words":len(words),"text":" ".join(w["word"] for w in words)}
    def gguf():
        from llama_cpp import Llama
        llm=Llama(model_path=cfg["gguf"],n_ctx=1024,n_threads=4,verbose=False)
        result=llm.create_chat_completion(messages=[{"role":"user","content":"Give one short documentary video title about the ocean."}],max_tokens=36,temperature=0)
        title=result["choices"][0]["message"]["content"]
        assert title and title.strip(),"Empty text generation"
        (out/"local-planning.txt").write_text(title,encoding="utf-8"); llm.close()
        return {"text":title}
    def flux():
        from PIL import Image
        file=out/"synthetic-portrait.png"
        e.image("Professional natural photographic head and shoulder portrait of a fictional adult male documentary host, frontal face, eyes open, closed mouth, real skin texture, soft studio lighting, neutral background, no lettering.",file,720,720,843)
        with Image.open(file) as image: image.verify()
        e.release_image()
        return {"path":str(file)}
    def video(fn,target):
        fn()
        info=probe(target); streams=info["streams"]
        assert any(s["codec_type"]=="video" for s in streams),"No video stream"
        assert float(info["format"]["duration"])>0,"Empty video"
        return {"path":str(target),"duration":info["format"]["duration"]}
    check("kokoro",voice); check("asr",asr,("kokoro",)); check("gguf",gguf)
    if profile!="core":
        check(cfg.get("image_backend","flux"),flux)
    if profile in ("cpu-presenter","portrait","full"):
        face=out/"sadtalker.mp4"; lip=out/"musetalk.mp4"
        check("sadtalker",lambda:video(lambda:e.sadtalker(out/"synthetic-portrait.png",out/"male-narration.wav",face),face),(cfg.get("image_backend","flux"),"kokoro"))
        if profile!="cpu-presenter":check("musetalk",lambda:video(lambda:e.musetalk(face,out/"male-narration.wav",lip),lip),("sadtalker",))
    if profile=="full":
        motion=out/"wan-motion.mp4"
        check("wan",lambda:video(lambda:e.motion("A slow natural cinematic camera move over a peaceful lake at sunrise, small realistic ripples and trees in the distance.",None,motion,1280,704,2,843),motion))
    if profile=="cpu-visual":
        from studio.v5.pipeline import render
        def demo():
            target=out/"cpu-neural-demo.mp4"
            plan={"title":"Visionary Minds local verification","style":"documentary","format":"square","shots":[{"id":"intro","title":"Local neural studio","narration":"Welcome to Visionary Minds. This is a local video studio test.","route":"asset_image","asset":str(out/"synthetic-portrait.png"),"rights":"Synthetic fictional adult portrait generated locally during this verification; visual and license review required"}]}
            result=render(plan,out,target,cfg,provided_audio=out/"male-narration.wav",preview=True)
            return {"path":str(target),"qa":result["qa"],"note":"Neural generated still + speech + ASR captions; not lip-synchronized motion"}
        check("video_export",demo,("sd15","kokoro","asr"))
    success=all(row["status"]=="passed" for row in rows.values())
    report["all_selected_models_passed"]=success
    atomic_json(out/"report.json",report)
    if statepath.is_file() and profile==state.get("profile") and Path(a.config).resolve()==ROOT/"config.v5.generated.json":
        state["verified_inference"]=success; state["verification_report"]=str(out/"report.json"); atomic_json(statepath,state)
    print("Report:",out/"report.json")
    return 0 if success else 1
if __name__=="__main__": raise SystemExit(main())
