"""Explicit, optional one-time model transfer. Never invoked by the renderer.
Read repository license/model card first, select a pinned revision. No API key required by
this program (gated repositories can refuse anonymous access).
"""
from pathlib import Path
import argparse,json,re,shutil
CATALOG={
 "flux":{"repo":"black-forest-labs/FLUX.1-schnell","dest":"models/flux-schnell","card":"https://huggingface.co/black-forest-labs/FLUX.1-schnell","license":"Apache-2.0 model card; check exact pinned artifacts"},
 "asr":{"repo":"Systran/faster-whisper-small","dest":"models/whisper-small-ct2","card":"https://huggingface.co/Systran/faster-whisper-small","license":"MIT model card; verify pinned artifacts"},
 "kokoro":{"repo":"hexgrad/Kokoro-82M","dest":None,"card":"https://huggingface.co/hexgrad/Kokoro-82M","license":"Apache-2.0 model card; default local HF cache"},
 "wan":{"repo":"Wan-AI/Wan2.2-TI2V-5B","dest":"models/Wan2.2-TI2V-5B","card":"https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B","license":"Verify model and repository terms before production"}
}
def main():
    p=argparse.ArgumentParser(description=__doc__);sp=p.add_subparsers(dest="cmd",required=True)
    sp.add_parser("list")
    f=sp.add_parser("fetch");f.add_argument("model",choices=CATALOG);f.add_argument("--revision",required=True,help="40-character commit SHA from model repository");f.add_argument("--accept-license-and-download",action="store_true");f.add_argument("--destination")
    a=p.parse_args()
    if a.cmd=="list":print(json.dumps(CATALOG,indent=2));return
    if not a.accept_license_and_download:raise SystemExit("Read the model card/license first and explicitly pass --accept-license-and-download")
    if not re.fullmatch("[a-fA-F0-9]{40}",a.revision):raise SystemExit("Use a pinned 40-character model commit SHA")
    from huggingface_hub import snapshot_download
    item=CATALOG[a.model]
    dest=a.destination or item["dest"]
    if a.model=="kokoro" and dest:raise SystemExit("Kokoro must use HF's default cache for the bundled KPipeline bridge")
    if dest:
        path=Path(dest).resolve();path.mkdir(parents=True,exist_ok=True)
        if any(path.iterdir()):raise SystemExit("Choose a new empty model destination to prevent mixing checkpoint versions")
        where=snapshot_download(repo_id=item["repo"],revision=a.revision,local_dir=path,token=False)
    else:where=snapshot_download(repo_id=item["repo"],revision=a.revision,token=False)
    receipt=Path("models")/f"{a.model}-download.json";receipt.parent.mkdir(exist_ok=True)
    receipt.write_text(json.dumps({"model":a.model,"repo":item["repo"],"revision":a.revision,"location":str(where),"license":item["license"],"download_only":True},indent=2)+"\n")
    print("Local snapshot:",where,"\nReceipt:",receipt)
if __name__=="__main__":main()
