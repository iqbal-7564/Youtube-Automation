import unittest,tempfile,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from studio.v5.spec import from_script,validate
from studio.v5.catalog import select_assets
from studio.v5.cinematic import Cinematic,still_frame,encode_still,camera_motion,background_prompt
from studio.v5.pipeline import needs
from studio.v5.config import load
from studio.core import probe,read_json
ROOT=Path(__file__).resolve().parents[1]
EX=ROOT/"examples/cinematic-camera"
class CinematicTests(unittest.TestCase):
    def test_catalog_assigns_distinct_relevant_backgrounds(self):
        p=from_script("How a camera captures light","documentary","square",(ROOT/"examples/adaptive-camera-script.txt").read_text(),"adaptive")
        p=select_assets(p,EX/"catalog.json")
        self.assertEqual([x["route"] for x in p["shots"]],["asset_image","diagram","comparison","diagram","text"])
        names=[Path(x["asset"] or x["background"]).name for x in p["shots"]]
        self.assertEqual(names,["camera-desk.png","neural-lens.png","aperture-macro.png","sensor-board.png","procedural-camera.png"])
        self.assertEqual(len(set(names)),5)
    def test_background_permissions_and_remote_block(self):
        p=from_script("A topic","documentary","square","First open it, then close it.","adaptive")
        s=p["shots"][0];s["background"]="image.png"
        with self.assertRaises(ValueError):validate(p)
        s["background_rights"]="Original operator file";s["background"]="https://example.com/image.png"
        with self.assertRaises(ValueError):validate(p)
    def test_motion_locked_and_monotonic(self):
        im=Image.new("RGB",(800,600));ImageDraw.Draw(im).rectangle((370,280,430,320),fill="white")
        self.assertEqual(still_frame(im,480,480,0,"locked").tobytes(),still_frame(im,480,480,1,"locked").tobytes())
        track=[]
        for t in np.linspace(0,1,31):
            a=np.array(still_frame(im,480,480,t,"pan_right"))[:,:,0].astype(float);track.append((a.sum(axis=0)*np.arange(480)).sum()/a.sum())
        self.assertTrue(all(x>=y-0.025 for x,y in zip(track,track[1:])))
        self.assertGreater(track[0]-track[-1],10)
        self.assertIn(camera_motion({"camera":"macro detail"}),("push","pull"))
    def test_graphic_layouts_dimensions(self):
        p=read_json(EX/"plan.json")
        for s in p["shots"][1:]:
            for w,h in [(540,540),(540,960),(960,540)]:
                scene=Cinematic(p,s,w,h,EX/s["background"])
                self.assertEqual(scene.frame(.9).size,(w,h))
                self.assertNotEqual(scene.frame(.1).tobytes(),scene.frame(.9).tobytes())
    def test_local_background_opt_in_needs(self):
        p=from_script("Science","documentary","square","First open it, then close it.","adaptive")
        self.assertNotIn("flux",needs(p,load(),True,True))
        p["background_policy"]="local_neural";p=validate(p)
        self.assertIn("flux",needs(p,load(),True,True))
        self.assertIn("Science",background_prompt(p,p["shots"][0]))
    def test_encode_exact_frames(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/"stable.mp4";encode_still(EX/"camera-desk.png",path,540,540,33,"pull")
            q=probe(path);self.assertEqual(q["streams"][0]["r_frame_rate"],"30/1")
            self.assertAlmostEqual(float(q["format"]["duration"]),1.1,places=2)
    def test_local_background_pipeline_fixture(self):
        from studio.v5.pipeline import render
        import shutil
        class Fixture:
            def __init__(self):self.calls=0
            def image(self,prompt,dest,w,h,seed):
                self.calls+=1;shutil.copyfile(EX/"sensor-board.png",dest)
            def release_image(self):pass
        p=from_script("Technology","documentary","square","First open it, then close it.","adaptive")
        p["background_policy"]="local_neural";fake=Fixture()
        with tempfile.TemporaryDirectory() as d:
            r=render(p,ROOT,Path(d)/"test.mp4",load(),ROOT/"examples/quantum-01.wav",True,True,False,lambda _:None,fake)
            self.assertTrue(r["qa"]["passed"]);self.assertEqual(fake.calls,1)
            self.assertTrue(r["injected_test_backend"]);self.assertIsNotNone(r["timeline"][0]["background_sha256"])
    def test_caption_boundaries(self):
        from studio.v5.alignment import align,cues
        p=from_script("Science","documentary","square","One two three four five six seven.\nEight nine ten eleven twelve.","adaptive")
        times,tokens,_=align(p["shots"],[],6,estimated=True)
        captions=cues(tokens,times)
        self.assertEqual(" ".join(x[2] for x in captions),"One two three four five six seven Eight nine ten eleven twelve")
        self.assertTrue(all(not (a<times[0]["end"]<b) for a,b,_ in captions))
    def test_generic_no_photo_layouts(self):
        p=from_script("Technology","documentary","youtube","First open it, then insert it.\nRed versus blue.\nMeasured values: Alpha=2, Beta=8.\nIn 1990 a model; in 2000 another model.\nRemember: use care.","adaptive")
        for s in p["shots"]:
            self.assertEqual(Cinematic(p,s,960,540).frame(.8).size,(960,540))
if __name__=="__main__":unittest.main()
