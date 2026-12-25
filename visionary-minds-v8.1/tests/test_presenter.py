import tempfile, unittest, wave
from pathlib import Path
import numpy as np
from studio.puppet import approximate_visemes,mouth_track,plates,POSES
from studio.core import validate
class PresenterTests(unittest.TestCase):
    def test_text_visemes(self):
        poses=approximate_visemes("A blue phone.")
        self.assertTrue(all(p in POSES for p,w in poses))
        self.assertIn("rest",[x[0] for x in poses])
    def test_silence_closes_mouth(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"silence.wav"
            with wave.open(str(p),"wb") as w:
                w.setparams((1,2,48000,0,"NONE",""));w.writeframes(b"\0"*96000)
            a,labels=mouth_track(p,"test",30)
            self.assertTrue(np.all(a==0));self.assertEqual(len(labels),30)
    def test_procedural_plan(self):
        p=validate({"title":"Host","style":"talking-head","format":"shorts","scenes":[{"title":"Intro","narration":"Hello.","visual":"procedural_head","seconds":2}]})
        self.assertEqual(p["scenes"][0]["visual"],"procedural_head")
if __name__=="__main__":unittest.main()
