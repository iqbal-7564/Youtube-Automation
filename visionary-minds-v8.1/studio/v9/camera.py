"""Curated camera lesson: original Blender plates, scientifically meaningful graphics."""
from pathlib import Path
from studio.v5.spec import validate

def direct_camera(plan,root):
    if plan["title"].strip().casefold()!="how a camera captures light":return plan
    base=Path(root)/"examples/cinematic-camera"
    plan["background_policy"]="catalog"
    for i,s in enumerate(plan["shots"]):
        n=s["narration"].lower()
        if s["route"] in ("diagram","comparison","text","chart","timeline"):
            name="aperture-macro.png" if "aperture" in n else "sensor-board.png" if "signal" in n else "camera-desk.png"
            s.update(background=str(base/name),background_rights="Original Blender 3D illustration, not filmed footage.")
        elif s["route"]=="photo":
            name="camera-desk.png" if i==0 else "procedural-camera.png" if "photograph" in n else "sensor-board.png"
            s.update(route="asset_image",prompt="",asset=str(base/name),rights="Original Blender 3D camera illustration; not real footage.",visual_intent="original modeled camera illustration",motion_style="pull" if i==0 else "locked",rationale="Camera lesson uses consistent reviewed 3D hardware instead of unrelated synthetic photos.")
    return validate(plan)
