"""Internal downloader, called only from explicit setup. Direct official Hugging Face."""
import json, sys
from pathlib import Path
from huggingface_hub import HfApi, snapshot_download
request=json.loads(sys.argv[1]); output=Path(sys.argv[2])
repo=request["repo"]
api=HfApi(endpoint="https://huggingface.co")
pending=json.loads(output.read_text()) if output.exists() else {}
if pending and pending.get("repo") != repo: raise RuntimeError("Conflicting download receipt")
revision=request["revision"] or pending.get("revision") or api.model_info(repo,token=False).sha
if not revision: raise RuntimeError("Could not resolve model revision")
output.write_text(json.dumps({"repo":repo,"revision":revision,"patterns":request["patterns"]}),encoding="utf-8")
kwargs=dict(repo_id=repo,revision=revision,token=False,allow_patterns=request["patterns"],endpoint="https://huggingface.co")
if request["dest"]: kwargs["local_dir"]=request["dest"]
location=snapshot_download(**kwargs)
# Kokoro's KPipeline uses default branch cache. Create its ref to the exact
# downloaded snapshot (not to a possibly changed remote main).
if not request["dest"]:
    snapshot=Path(location)
    if snapshot.name != revision: raise RuntimeError("Unexpected snapshot revision")
    ref=snapshot.parent.parent/"refs"/"main"; ref.parent.mkdir(parents=True,exist_ok=True)
    ref.write_text(revision,encoding="utf-8")
output.write_text(json.dumps({"repo":repo,"revision":revision,"location":location,"patterns":request["patterns"]},indent=2),encoding="utf-8")
