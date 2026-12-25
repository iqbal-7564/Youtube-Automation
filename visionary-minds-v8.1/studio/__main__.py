import argparse,sys,json,shutil,importlib.util,subprocess
from pathlib import Path
from .core import *
from .models import plan_with_llm
from .editor import produce
def get_config(path):
    return read_json(path) if path else {}
def main(argv=None):
    p=argparse.ArgumentParser(description="Visionary Minds V4 — local-first video studio, no cloud API keys")
    sp=p.add_subparsers(dest="action",required=True)
    d=sp.add_parser("doctor",help="Inspect local tools and model configuration")
    d.add_argument("--config")
    pl=sp.add_parser("plan")
    pl.add_argument("--title",required=True);pl.add_argument("--style",choices=STYLES,default="documentary");pl.add_argument("--format",choices=FORMATS,default="shorts");pl.add_argument("--visual",choices=("text","ai_image","ai_video","talking_head","procedural_head"),default="text");pl.add_argument("--script");pl.add_argument("--config");pl.add_argument("--brief",default="");pl.add_argument("--scenes",type=int,default=6);pl.add_argument("--output",required=True)
    r=sp.add_parser("render");r.add_argument("plan");r.add_argument("--config");r.add_argument("--voice",choices=("silent","local","provided"),default="silent");r.add_argument("--output",required=True);r.add_argument("--preview",action="store_true");r.add_argument("--no-captions",action="store_true")
    t=sp.add_parser("ui",help="Launch local browser studio");t.add_argument("--port",type=int,default=8765)
    a=p.parse_args(argv)
    if a.action=="doctor":
        c=get_config(a.config)
        print(json.dumps({"ffmpeg":shutil.which("ffmpeg"),"ffprobe":shutil.which("ffprobe"),"optional_packages":{m:importlib.util.find_spec(m) is not None for m in ("llama_cpp","diffusers","torch","kokoro")},"gguf_exists":bool(c.get("gguf") and Path(c["gguf"]).is_file()),"image_model_exists":bool(c.get("image_model") and Path(c["image_model"]).is_dir()),"configured_adapters":list(c.get("adapters",{})),"note":"Installed packages and paths are not proof of successful model inference."},indent=2));return
    if a.action=="plan":
        if a.script:plan=make_manual(a.title,a.style,a.format,Path(a.script).read_text(encoding="utf-8"),a.visual)
        else:plan=plan_with_llm(a.title,a.style,a.format,get_config(a.config),a.brief,a.visual,a.scenes)
        out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
        if out.exists():raise FileExistsError(out)
        write_json(out,plan);print(out);return
    if a.action=="render":
        path=Path(a.plan).resolve();produce(read_json(path),path.parent,a.output,get_config(a.config),a.voice,not a.no_captions,a.preview);return
    from .ui import serve
    serve(a.port)
if __name__=="__main__":
    try:main()
    except (ValueError,RuntimeError,OSError,subprocess.CalledProcessError) as exc:print(f"Error: {exc}",file=sys.stderr);sys.exit(1)
