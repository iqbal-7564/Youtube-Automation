import json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import setup_v5 as s
from studio.v5.config import load

class SetupTests(unittest.TestCase):
    def test_no_gpu_blocks_full(self):
        with patch.object(s,"gpus",return_value=[]):
            report=s.preflight("full")
        self.assertFalse(report["ready_to_install"])
        self.assertTrue(any("NVIDIA GPU" in x for x in report["blockers"]))
    def test_profiles(self):
        full=s.generated_config("full")
        self.assertEqual(full["presenter_backend"],"sadtalker+musetalk")
        self.assertIn("envs/wan/bin/python", full["wan"]["python"])
        self.assertFalse(full["rights"]["commercial"])
        core=s.generated_config("core")
        self.assertEqual(core["device"],"cpu")
        self.assertEqual(core["flux"]["path"],"")
        self.assertEqual(core["wan"]["repo"],"")
        self.assertEqual(s.generated_config("portrait")["wan"]["weights"],"")
    def test_cache_config(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ):
            path=Path(d)/"cfg.json"
            s.atomic_json(path,s.generated_config("full"))
            cfg=load(path)
            self.assertEqual(os.environ["HF_HOME"],str(Path(d)/"models/hf-cache"))
            self.assertEqual(cfg["sadtalker"]["python"],str(Path(d)/"models/envs/sadtalker/bin/python"))
    def test_completed_stage_is_resumable(self):
        with tempfile.TemporaryDirectory() as d, patch.object(s,"STATE",Path(d)/"state.json"):
            setup=s.Setup("full"); calls=[]
            setup.step("dummy",lambda:calls.append("ran"))
            setup.step("dummy",lambda:calls.append("ran-again"))
            self.assertEqual(calls,["ran"])
            self.assertEqual(json.loads(s.STATE.read_text())["completed"],["dummy"])
    def test_failed_stage_not_completed(self):
        with tempfile.TemporaryDirectory() as d, patch.object(s,"STATE",Path(d)/"state.json"):
            setup=s.Setup("full")
            def fail(): raise RuntimeError("test error")
            with self.assertRaises(RuntimeError): setup.step("failed",fail)
            state=json.loads(s.STATE.read_text())
            self.assertNotIn("failed",state["completed"])
            self.assertEqual(state["active"],"failed")
    def test_blocked_install_does_not_run(self):
        with patch.object(s,"preflight",return_value={"blockers":["No GPU"],"ready_to_install":False}),patch.object(s.Setup,"install") as install,patch("sys.argv",["setup","--install","--accept-downloads"]):
            self.assertEqual(s.main(),2)
            install.assert_not_called()

if __name__=="__main__":unittest.main()
