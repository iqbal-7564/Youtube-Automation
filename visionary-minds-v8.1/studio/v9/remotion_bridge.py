"""Optional Remotion alpha overlay. No paid license/key is requested or stored."""
from pathlib import Path
import json,os,subprocess
def render_overlay(directory,frames,out):
    if os.environ.get("VM_REMOTION_FREE_LICENSE_CONFIRMED")!="1":
        raise RuntimeError("Confirm Remotion free-license eligibility before enabling this optional renderer.")
    directory=Path(directory).resolve()
    cli=directory/"node_modules/.bin/remotion"
    if not cli.is_file():raise RuntimeError("Install the pinned Remotion dependencies using npm ci.")
    subprocess.run([str(cli),"render","src/index.tsx","BrandOverlay",str(Path(out).resolve()),"--codec=prores","--prores-profile=4444","--pixel-format=yuva444p10le","--props="+json.dumps({"frames":frames}),"--concurrency=2","--license-key=free-license"],cwd=directory,check=True,timeout=900)
    return out
