"""Integration fixtures simulate neural engines using test patterns; no real model inference."""
from pathlib import Path
import tempfile,shutil,unittest
from studio.core import media
from studio.v5.pipeline import render
from studio.v5.config import load
BASE=Path(__file__).resolve().parent.parent
class FixtureEngines:
    def __init__(self):self.presenter_calls=0;self.motion_calls=0
    def release_image(self):pass
    def presenter(self,portrait,driver,audio,dest):
        self.presenter_calls+=1
        media(["-y","-f","lavfi","-i","testsrc2=size=320x240:rate=30","-t","6","-c:v","libx264","-pix_fmt","yuv420p",dest]);return dest
    def image(self,prompt,dest,w,h,seed):
        shutil.copyfile(BASE/"examples/chip-cgi.png",dest);return dest
    def motion(self,prompt,ref,dest,w,h,secs,seed):
        self.motion_calls+=1
        pattern="color=c=red:size=320x240:rate=30" if self.motion_calls==1 else "testsrc2=size=320x240:rate=30"
        media(["-y","-f","lavfi","-i",pattern,"-t",str(secs+.25),"-c:v","libx264","-pix_fmt","yuv420p",dest]);return dest
class Routing(unittest.TestCase):
    def test_identity_master_once(self):
        engine=FixtureEngines()
        p={"version":5,"title":"Test fixture","style":"documentary","format":"shorts","presenter":{"portrait":str(BASE/"examples/phone-cgi.png"),"rights":"Original test fixture, not a person"},"shots":[
          {"title":"Host","narration":"Inside the chip","route":"presenter"},
          {"title":"Cutaway","narration":"in your phone,","route":"photo","prompt":"test"},
          {"title":"Host returns","narration":"something extraordinary happens.","route":"presenter"}]}
        with tempfile.TemporaryDirectory() as td:
            report=render(p,BASE,Path(td)/"route.mp4",load(),BASE/"examples/quantum-01.wav",True,True,False,lambda _:None,engine)
            self.assertTrue(report["qa"]["passed"]);self.assertEqual(engine.presenter_calls,1)
            a,b=[r["identity_sha256"] for r in report["timeline"] if r["route"]=="presenter"];self.assertEqual(a,b)
            self.assertTrue(report["injected_test_backend"])
    def test_regenerate_same_route(self):
        engine=FixtureEngines()
        p={"version":5,"title":"Test fixture","style":"documentary","format":"shorts","shots":[{"title":"Motion","narration":"Inside the chip in your phone, something extraordinary happens.","route":"motion","prompt":"test"}]}
        with tempfile.TemporaryDirectory() as td:
            report=render(p,BASE,Path(td)/"motion.mp4",load(),BASE/"examples/quantum-01.wav",True,True,False,lambda _:None,engine)
            self.assertTrue(report["qa"]["passed"]);self.assertEqual(engine.motion_calls,2)
            self.assertEqual(report["timeline"][0]["route"],"motion");self.assertEqual(len(report["timeline"][0]["attempts"]),2)
if __name__=="__main__":unittest.main()
