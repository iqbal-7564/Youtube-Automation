"""Optional concrete local model bridges; install and download weights first.

These are not bundled model weights. Version compatibility depends on your installed
third-party stack. No cloud endpoint is called by this module.
"""
from pathlib import Path
import argparse,sys,tempfile,shutil
from .core import local_dir,local_file,run,duration
from .models import set_offline
def cog(args):
    set_offline()
    import torch
    from diffusers import CogVideoXPipeline
    from diffusers.utils import export_to_video
    model=local_dir(args.model,"Local CogVideoX model directory")
    device=args.device
    pipe=CogVideoXPipeline.from_pretrained(str(model),local_files_only=True,torch_dtype=torch.bfloat16 if device=="cuda" else torch.float32)
    if device=="cuda" and args.offload:pipe.enable_model_cpu_offload()
    else:pipe.to(device)
    # The classic CogVideoX pipeline has model-specific native resolution and frame count;
    # the main editor handles canvas fit and timing. Newer variants may need a custom adapter.
    frames=pipe(prompt=args.prompt,num_videos_per_prompt=1,num_inference_steps=args.steps,num_frames=49,guidance_scale=6.0,generator=torch.Generator(device="cpu").manual_seed(args.seed)).frames[0]
    export_to_video(frames,args.output,fps=8)
def sadtalker(args):
    set_offline()
    repo=local_dir(args.repo,"Installed SadTalker checkout")
    script=local_file(repo,"inference.py","SadTalker inference script")
    audio=local_file(Path.cwd(),args.audio,"Scene narration")
    portrait=local_file(Path.cwd(),args.portrait,"Presenter portrait")
    output=Path(args.output).resolve()
    with tempfile.TemporaryDirectory(prefix="sadtalker-") as td:
        run([args.python,script,"--driven_audio",audio,"--source_image",portrait,"--result_dir",td,"--still","--preprocess","full"],cwd=repo)
        # Refuse to choose randomly if an installed version returns several ambiguous results.
        files=list(Path(td).glob("*.mp4"))
        if len(files)!=1:
            files=[f for f in Path(td).rglob("*.mp4") if not f.name.startswith("temp")]
        if len(files)!=1:raise RuntimeError("Expected one finished SadTalker MP4; configure an adapter for this installed version")
        shutil.copyfile(files[0],output)
def main():
    p=argparse.ArgumentParser();sp=p.add_subparsers(dest="model_type",required=True)
    c=sp.add_parser("cogvideox");c.add_argument("--model",required=True);c.add_argument("--prompt",required=True);c.add_argument("--output",required=True);c.add_argument("--seed",type=int,default=2026);c.add_argument("--device",choices=("cpu","cuda"),default="cuda");c.add_argument("--steps",type=int,default=30);c.add_argument("--offload",action="store_true")
    s=sp.add_parser("sadtalker");s.add_argument("--repo",required=True);s.add_argument("--python",default=sys.executable);s.add_argument("--portrait",required=True);s.add_argument("--audio",required=True);s.add_argument("--output",required=True)
    a=p.parse_args()
    if a.model_type=="cogvideox":cog(a)
    else:sadtalker(a)
if __name__=="__main__":main()
