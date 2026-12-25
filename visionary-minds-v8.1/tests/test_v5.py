import tempfile,unittest,json,copy,wave,sys
from pathlib import Path
from studio.core import media,read_json,sha
from studio.v5.spec import validate,from_script
from studio.v5.config import load,require_ready,require_rights,readiness
from studio.v5.pipeline import needs,render,approve,prepare_presenter
from studio.v5.alignment import align
from studio.v5.quality import photo_check,video_check
BASE=Path(__file__).resolve().parent.parent
def shot(text="Hello there.",route="photo",**kw):
    return {"id":"s001","title":"Opening","narration":text,"route":route,"prompt":"Photographic portrait in a room",**kw}
def plan(s=None):
    return {"version":5,"title":"Test","style":"documentary","format":"shorts","presenter":{"portrait_prompt":"Fictional adult male presenter"},"shots":[s or shot()]}
class V5Tests(unittest.TestCase):
    def test_example(self):
        p=validate(read_json(BASE/"examples/v5/quantum-hybrid.json"));self.assertGreater(len({s["route"] for s in p["shots"]}),2)
    def test_mixed_director(self):
        p=from_script("Test","documentary","shorts","First line.\nSecond shot.\nThird shot.\nLast line.")
        self.assertEqual([s["route"] for s in p["shots"]],["presenter","motion","photo","presenter"])
    def test_no_cgi_fallback(self):
        with self.assertRaisesRegex(ValueError,"unsupported visual route"):validate(plan(shot(route="procedural_head")))
    def test_no_remote_asset(self):
        with self.assertRaisesRegex(ValueError,"local files only"):validate(plan(shot(route="asset_image",asset="https://example.com/photo.png",rights="user rights")))
    def test_rights_missing(self):
        with self.assertRaisesRegex(ValueError,"permission"):validate(plan(shot(route="asset_video",asset="clip.mp4")))
    def test_injection_reject(self):
        with self.assertRaisesRegex(ValueError,"unknown fields"):validate(plan(shot(command="run something")))
    def test_model_needs(self):
        p=validate(read_json(BASE/"examples/v5/quantum-hybrid.json"));self.assertEqual(set(needs(p,load())),{"asr","kokoro","flux","sadtalker","wan"})
    def test_no_unlicensed_commercial(self):
        c=load();c["rights"]["commercial"]=True
        with self.assertRaisesRegex(RuntimeError,"Commercial rights"):require_rights(c,"musetalk")
    def test_preflight_unavailable(self):
        with self.assertRaisesRegex(RuntimeError,"No hosted or CGI fallback"):require_ready(load(),"flux")
    def test_asr_aligned(self):
        s=[shot("Hello there."),{"id":"s002","narration":"Good morning."}]
        a=[{"word":w,"start":t,"end":t+.3} for w,t in [("Hello",.1),("there",.6),("Good",1.3),("morning",2.)]]
        rows,tokens,r=align(s,a,2.7);self.assertEqual(r["coverage"],1);self.assertEqual(len(rows),2);self.assertEqual(r["total_frames"],81);self.assertLess(rows[0]["end"],rows[1]["end"])
    def test_asr_mismatch(self):
        with self.assertRaisesRegex(RuntimeError,"match too low"):align([shot("Hello there.")],[{"word":"different","start":0,"end":1}],1.2)
    def test_estimated_label(self):
        _,_,r=align([shot()],[],2,estimated=True);self.assertEqual(r["method"],"estimated-preview");self.assertIsNone(r["coverage"])
    def test_model_path_block(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"presenter";p.mkdir()
            raw=plan(shot(route="presenter"))
            raw["presenter"]={"portrait":str(BASE/"examples/phone-cgi.png"),"rights":"Original fixture","approved_sha256":"0"*64}
            with self.assertRaisesRegex(RuntimeError,"differs"):prepare_presenter(validate(raw),BASE,p,load(),preview=True)
    def test_motion_qa(self):
        with tempfile.TemporaryDirectory() as td:
            td=Path(td);motion=td/"m.mp4";frozen=td/"f.mp4"
            media(["-y","-f","lavfi","-i","testsrc2=size=320x240:rate=25","-t","2","-c:v","libx264","-pix_fmt","yuv420p",motion])
            media(["-y","-f","lavfi","-i","color=c=red:size=320x240:rate=25","-t","2","-c:v","libx264","-pix_fmt","yuv420p",frozen])
            self.assertGreater(video_check(motion,1.5,need_motion=True)["mean_frame_change"],.12)
            with self.assertRaisesRegex(RuntimeError,"frozen"):video_check(frozen,1.5,need_motion=True)
            with self.assertRaisesRegex(RuntimeError,"too short"):video_check(motion,4)
    def test_real_asset_pipeline(self):
        with tempfile.TemporaryDirectory() as td:
            root=BASE/"examples";out=Path(td)/"asset-test.mp4"
            p={"version":5,"title":"Local integration test","style":"documentary","format":"shorts","shots":[
                {"id":"s001","title":"Inside the chip","narration":"Inside the chip in your phone,","route":"asset_image","asset":"phone-cgi.png","rights":"Original V3.1 CGI test fixture; not photorealistic"},
                {"id":"s002","title":"A concept","narration":"something extraordinary happens.","route":"diagram","labels":["Input","Output"]}]}
            r=render(p,root,out,load(),provided_audio=root/"quantum-01.wav",preview=True,estimated_timing=True,progress=lambda _:None)
            self.assertTrue(r["qa"]["passed"]);self.assertEqual(r["model_inference"],[]);self.assertEqual(r["review_status"],"PENDING_HUMAN_REVIEW");self.assertEqual(r["sha256"],sha(out))
            self.assertTrue(out.with_suffix(".words.json").is_file())
            review=Path(td)/"review.json";review.write_text("{}")
            with self.assertRaisesRegex(RuntimeError,"Preview"):approve(out,review)
    def test_estimate_production_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError,"only in explicit preview"):render(plan(),BASE,Path(td)/"x.mp4",load(),estimated_timing=True,preview=False)
if __name__=="__main__":unittest.main()
