from __future__ import annotations
import argparse,json,sys,subprocess
from pathlib import Path
from studio.core import STYLES,FORMATS,write_json,read_json
from .spec import validate,from_script,from_llm
from .config import load,readiness
from .evidence import report_status
from .pipeline import needs,prepare_presenter,render,approve
from .engines import Engines
def main():
    p=argparse.ArgumentParser(description="Visionary Minds V8 — adaptive local visual studio, no hosted inference")
    sp=p.add_subparsers(dest="cmd",required=True)
    for name in ("doctor","plan","prepare-presenter","render","ui"):
        s=sp.add_parser(name);s.add_argument("--config",default=None)
        if name=="doctor":s.add_argument("--project")
        elif name=="plan":
            s.add_argument("--title",required=True);s.add_argument("--style",choices=STYLES,default="documentary");s.add_argument("--format",choices=FORMATS,default="shorts");s.add_argument("--mode",choices=("adaptive","hybrid","presenter","cinematic","illustrated"),default="adaptive");s.add_argument("--script");s.add_argument("--brief",default="");s.add_argument("--output",required=True);s.add_argument("--portrait",default="");s.add_argument("--rights",default="");s.add_argument("--asset-catalog",help="Optional local JSON of authorized tagged photos/clips (adaptive only)");s.add_argument("--background-policy",choices=("catalog","local_neural"),default="catalog",help="Use local neural imagery for graphic scenes lacking matched context (requires image weights)")
        elif name=="prepare-presenter":s.add_argument("project");s.add_argument("--output",required=True)
        elif name=="render":s.add_argument("project");s.add_argument("--audio");s.add_argument("--output",required=True);s.add_argument("--preview",action="store_true");s.add_argument("--allow-estimated-timing",action="store_true");s.add_argument("--discard-assets",action="store_true")
        else:s.add_argument("--port",type=int,default=8765)
    s=sp.add_parser("approve");s.add_argument("video");s.add_argument("--review",required=True)
    a=p.parse_args()
    if a.cmd=="approve":print(approve(a.video,a.review));return
    cfg=load(a.config)
    if a.cmd=="doctor":
        report=report_status(cfg)
        if a.project:report["project_models"]=needs(validate(read_json(a.project)),cfg)
        print(json.dumps(report,indent=2));return
    if a.cmd=="plan":
        plan=from_script(a.title,a.style,a.format,Path(a.script).read_text(encoding="utf-8"),a.mode,a.portrait,a.rights) if a.script else from_llm(a.title,a.style,a.format,a.brief,cfg,a.mode)
        plan["background_policy"]=a.background_policy
        plan=validate(plan)
        if a.asset_catalog:
            if a.mode!="adaptive":raise ValueError("Asset catalog requires adaptive mode")
            from .catalog import select_assets
            plan=select_assets(plan,a.asset_catalog)
        out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
        if out.exists():raise FileExistsError(out)
        write_json(out,plan);print(out);return
    if a.cmd=="prepare-presenter":
        path=Path(a.project).resolve();out=Path(a.output).resolve()
        if out.exists():raise FileExistsError(out)
        _,_,info=prepare_presenter(validate(read_json(path)),path.parent,out,cfg,Engines(cfg),True)
        print(json.dumps(info,indent=2));return
    if a.cmd=="render":
        path=Path(a.project).resolve();render(read_json(path),path.parent,a.output,cfg,a.audio,a.allow_estimated_timing,a.preview,not a.discard_assets);return
    from .ui import serve
    serve(cfg,a.port)
if __name__=="__main__":
    try:main()
    except (ValueError,RuntimeError,OSError,ImportError,subprocess.CalledProcessError) as e:
        print("ERROR:",e,file=sys.stderr);sys.exit(1)
