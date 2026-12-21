import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch
import array
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"pipeline/scripts"))
import editing_v33 as e
import stock_v33 as stock
import editing_v32

def timeline(w=180,h=320):
    return {"profile":"shorts","width":w,"height":h,"total_duration_seconds":16.017,
            "scenes":[{"scene_id":i+1,"start_ms":a,"end_ms":b,"duration_ms":b-a,"segment_label":label,
                       "script_text":"Black holes bend the light around them.", "visual_keywords":["black holes"],
                       "word_boundaries":[{"start":100,"end":400,"text":"Black"},{"start":400,"end":800,"text":"holes"}]}
                      for i,(a,b,label) in enumerate([(0,4001,"HOOK"),(4001,8003,"TENSION"),(8003,12007,"CORE"),(12007,16017,"PAYOFF")])]}

class EditorialTests(unittest.TestCase):
    def test_relevance_and_queries(self):
        self.assertEqual(e.relevance("black holes","black leather jacket"),0)
        self.assertEqual(e.relevance("black holes","black hole accretion disk"),1)
        self.assertEqual(stock.queries({"visual_keywords":["dramatic cinematic","black holes"],"script_text":"Black holes bend light"}),["black holes"])
    def test_locked_timing(self):
        t=timeline();before=e.timing(t)
        with tempfile.TemporaryDirectory() as d:
            e.plan(t,"SPACE",Path(d))
        self.assertEqual(before,e.timing(t));self.assertEqual(sum(s["v33_edit"]["frames"] for s in t["scenes"]),481)
        t["scenes"][1]["start_ms"]+=1
        with self.assertRaises(ValueError): e.frame_boundaries(t)
    def test_adaptive(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);self.assertEqual(e.adaptive(p,"SPACE")["samples"],0)
            rows=[dict(profile="shorts",intent="SPACE",video_id=str(i),analytics_fetched=True,lifetime_views=120,avg_view_pct=50,retention_at_25pct=55) for i in range(5)]
            e.atomic_json(p/"video_results.json",rows)
            self.assertEqual(e.adaptive(p,"SPACE")["mode"],"faster_hook")
            e.atomic_json(p/"video_results.json",rows[:1]*6)
            self.assertEqual(e.adaptive(p,"SPACE")["mode"],"default")
    def test_metadata_selection(self):
        class Response:
            ok=True
            def json(self):
                return {"photos":[{"id":1,"alt":"Black leather jacket","src":{"large2x":"https://images.pexels.com/1"}},
                    {"id":2,"alt":"Black hole","src":{"large2x":"https://images.pexels.com/2"}}]}
        with patch.dict(os.environ,{"PEXELS_API_KEY":"offline"}), patch.object(stock.requests,"get",return_value=Response()):
            self.assertEqual([x["id"] for x in stock.candidates("pexels-photo","black holes")],["pexels-photo:2"])
    def test_asset_memory_and_failure(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);t=timeline();t["scenes"]=t["scenes"][:2]
            def fake_candidates(provider,q):
                return [{"id":"pexels-video:"+str(i),"kind":"video","score":1,"query":q} for i in range(4)]
            def fake_download(c,p,old,known):
                return {**c,"file":p.name,"sha256":"hash"+c["id"],"legacy_hash":"md5"+c["id"]}
            with patch.object(stock,"candidates",side_effect=fake_candidates),patch.object(stock,"download",side_effect=fake_download):
                stock.fetch(t,root/"visuals",root/"logs")
                self.assertEqual(len(e.read_json(root/"logs/v33_asset_memory.json",[])),4)
                with self.assertRaises(RuntimeError): stock.fetch(t,root/"visuals",root/"logs")
    def test_no_provenance(self):
        with tempfile.TemporaryDirectory() as d:
            t=e.plan(timeline(),"SPACE",Path(d))
            with self.assertRaisesRegex(RuntimeError,"provenance"): e.creative_check(t,Path("missing"))

@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg unavailable; run in CI or install locally")
class RenderTests(unittest.TestCase):
    def test_synthetic_render(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); vis=root/"visuals";vis.mkdir()
            w,h=(1080,1920) if os.getenv("VM_V33_FULL_RENDER")=="1" else (180,320)
            t=timeline(w,h)
            music=root/"beat.wav"
            with wave.open(str(music),"wb") as f:
                f.setparams((1,2,8000,0,"NONE","not compressed"))
                pcm=array.array("h",(int(14000*math.sin(2*math.pi*220*i/8000)) if i%4000<320 else 0 for i in range(8000*17)))
                f.writeframes(pcm.tobytes())
            e.plan(t,"SPACE",root,music)
            self.assertGreater(len(t["v33"]["beats"]),10)
            for i,sc in enumerate(t["scenes"]):
                names=[];entries=[]
                for j in range(2):
                    # Moving clips for hook/payoff, stills for explanatory dissolves.
                    ext=".mp4" if i in (0,3) else ".jpg"
                    name=f"fixture_{i}_{j}{ext}";path=vis/name
                    args=["-f","lavfi","-i",f"testsrc2=size={w}x{h}:rate=30","-vf",f"hue=h={(i*2+j)*17}"]
                    args+=["-t","3","-c:v","libx264","-threads","2","-pix_fmt","yuv420p"] if ext==".mp4" else ["-frames:v","1","-threads","1"]
                    e.run(["ffmpeg","-v","error","-y",*args,str(path)])
                    names.append(name);entries.append({"id":name,"sha256":e.file_hash(path),"score":1})
                sc.update(visual_file=names[0],extra_visual_files=names[1:],v33_assets=entries,clip_type="video" if i in (0,3) else "image")
            result=e.render(t,root)
            self.assertEqual(e.video_frames(result),481)
            self.assertTrue(any(s["v33_edit"]["transition"]=="dissolve" for s in t["scenes"]))
            self.assertTrue(any(s["v33_edit"]["beat_matched"] for s in t["scenes"]))
            # Real V3.2 speech-timed caption generator, mocked speech timestamps only.
            ass=editing_v32.captions(t,root/"subtitles")
            final=root/"final.mp4"
            e.run(["ffmpeg","-v","error","-y","-i",str(result),"-i",str(music),
                   "-vf","ass='"+str(ass).replace("\\","/").replace(":","\\:")+"'","-t",str(t["total_duration_seconds"]),
                   "-c:v","libx264","-threads","2","-preset","veryfast","-c:a","aac",str(final)])
            report=e.creative_check(t,final)
            self.assertEqual(report["frames"],481)
            self.assertGreater(report["beat_matched_cuts"],0)
            if w==1080:
                import v3_guard
                v3_guard.validate_render(final)
