import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from studio.v9.editorial import select,digest,load_catalog,analyze
from studio.v9.camera import direct_camera
from studio.v9.brand import branded_ass
from studio.v5.spec import from_script
from scripts.publish_short import metadata
from scripts.prepare_footage import prepare
ROOT=Path(__file__).resolve().parents[1]
class V9Tests(unittest.TestCase):
    def test_camera_curated_and_scientific_graphics(self):
        topic=json.loads((ROOT/"projects/auto-topics.json").read_text())[0]
        p=direct_camera(from_script(topic["title"],"documentary","shorts","\n".join(topic["shots"]),"adaptive"),ROOT)
        self.assertEqual(p["background_policy"],"catalog")
        self.assertEqual(p["shots"][0]["route"],"asset_image")
        self.assertEqual(p["shots"][2]["route"],"comparison")
        for s in p["shots"]:
            self.assertTrue(s["background"] or s["asset"])
    def test_licensed_selection_and_reject_bad_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);f=d/"footage.mp4";f.write_bytes(b"test fixture")
            r={"path":f.name,"tags":["lava molten rock"],"creator":"Creator","source_url":"https://example.com/source","license":"CC-BY-4.0","sha256":digest(f)}
            c=d/"catalog.json";c.write_text(json.dumps([r]))
            p=from_script("Lava","documentary","shorts","Molten rock flows as lava.","adaptive")
            with patch("studio.v9.editorial.analyze",return_value={"accepted":True,"duration":20,"score":.8}):
                p,a=select(p,c)
                self.assertEqual(p["shots"][0]["route"],"asset_video")
                self.assertTrue(a[0]["selected"])
            m=metadata({"title":"Lava","v9":{"footage":a}},{"shots":["Molten rock flows as lava."]},"2026-12-26T07:00:00Z",False)
            self.assertIn("Creator | CC-BY-4.0",m["snippet"]["description"])
            r["license"]="Unknown";c.write_text(json.dumps([r]))
            with self.assertRaises(ValueError):load_catalog(c)
            r["license"]="CC0-1.0";r["sha256"]="0"*64;c.write_text(json.dumps([r]))
            with self.assertRaises(ValueError):load_catalog(c)
    def test_empty_catalog_and_untouched_routes(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=prepare("Unrelated topic",tmp)
            self.assertEqual(json.loads(c.read_text()),[])
            p=from_script("Camera","documentary","shorts","First light enters the lens, then reaches the sensor.","adaptive")
            self.assertEqual(select(p,c)[0]["shots"][0]["route"],"diagram")
    def test_brand_cues_and_footage_label(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"brand.ass"
            branded_ass(f,[(0,2,"Hello {bad}")],[{"start":0,"end":2,"route":"asset_video","visual_intent":"licensed real footage"}],1080,1920)
            s=f.read_text();self.assertIn("VISIONARY MINDS",s);self.assertIn("LICENSED FOOTAGE",s);self.assertNotIn("{bad}",s)
    def test_remotion_license_gate(self):
        from studio.v9.remotion_bridge import render_overlay
        import os
        with patch.dict(os.environ,{"VM_REMOTION_FREE_LICENSE_CONFIRMED":"0"}):
            with self.assertRaises(RuntimeError):render_overlay(".",30,"unused.mov")
    def test_real_pixel_rejection(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"black.mp4"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=black:s=640x480:d=3","-c:v","libx264","-threads","1",str(f)],check=True)
            self.assertFalse(analyze(f)["accepted"])
if __name__=="__main__":unittest.main()
