import json, tempfile, unittest, sys, subprocess
from pathlib import Path
from studio.core import *
from studio.models import adapter
from studio.editor import produce,caption_cues
BASE=Path(__file__).resolve().parent.parent
class StudioTests(unittest.TestCase):
    def base(self):
        return {"title":"Demo","style":"explainer","format":"shorts","scenes":[{"title":"Demo","visual":"text","narration":"Example spoken sentence.","seconds":1}]}
    def test_formats(self):
        self.assertEqual(FORMATS["shorts"],(1080,1920));self.assertEqual(FORMATS["youtube"],(1920,1080));self.assertEqual(FORMATS["square"],(1080,1080))
    def test_styles(self):
        for style in STYLES:
            p=self.base();p["style"]=style;self.assertEqual(validate(p)["style"],style)
    def test_unknown_field(self):
        p=self.base();p["scenes"][0]["command"]="unsafe"
        with self.assertRaises(ValueError):validate(p)
    def test_bad_chart(self):
        p=self.base();p["scenes"][0].update(visual="chart",labels=["One"],values=[-2])
        with self.assertRaises(ValueError):validate(p)
    def test_bad_path(self):
        with self.assertRaises(ValueError):local_file(BASE,"https://example.org/test.mp4","test")
    def test_dialogue(self):
        p=make_manual("Intro","talking-head","shorts","Welcome.\nNext step.","talking_head")
        self.assertEqual(len(p["scenes"]),2);self.assertEqual(p["scenes"][1]["visual"],"talking_head")
    def test_manual_empty(self):
        with self.assertRaises(ValueError):make_manual("Demo","documentary","youtube","")
    def test_captions(self):
        cues=caption_cues("A brief phrase and a second phrase.",0.,3.,540,960)
        self.assertTrue(cues);self.assertAlmostEqual(cues[-1][1],3.)
    def test_missing_adapter(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(RuntimeError):adapter({},"talking_head",Path(td)/"x.mp4")
    def test_adapter_contract(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/"test.txt"
            cfg={"adapters":{"test":[sys.executable,"-c","import pathlib,sys; pathlib.Path(sys.argv[1]).write_text(sys.argv[2])","{output}","{prompt}"]}}
            # No embedded braces in command strings; prompt is data and is not interpreted by a shell.
            adapter(cfg,"test",out,prompt="Hello; $unexpanded")
            self.assertEqual(out.read_text(),"Hello; $unexpanded")
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"a.mp4";path.touch()
            with self.assertRaises(FileExistsError):produce(self.base(),BASE,path,{},preview=True,progress=lambda _:None)
    def test_local_render(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"a.mp4";p=self.base();p["format"]="square";p["scenes"][0].update(visual="diagram",labels=["Input","Output"])
            report=produce(p,BASE,path,{},preview=False,progress=lambda _:None)
            self.assertTrue(report["qa"]["passed"]);self.assertEqual(report["resolution"],[1080,1080]);self.assertTrue(path.with_suffix(".srt").is_file())
    def test_talking_head_fail_closed(self):
        p=self.base();p["scenes"][0].update(visual="talking_head")
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError,"requires local or supplied speech"):
                produce(p,BASE,Path(td)/"a.mp4",{},preview=True,progress=lambda _:None)
    def test_example_plans(self):
        for f in (BASE/"examples").glob("*.json"):self.assertTrue(validate(read_json(f))["scenes"])
if __name__=="__main__":unittest.main()
