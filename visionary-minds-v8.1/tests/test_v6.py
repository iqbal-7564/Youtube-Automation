import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from studio.v5.jobs import JobStore, DashboardLock, BusyError
from studio.v5.config import load,readiness
from studio.v5.pipeline import needs
from studio.v5.spec import validate
from studio.v5.evidence import config_fingerprint,report_status,checkpoint_fingerprint
from setup_cpu import config,MODELS

class V6Tests(unittest.TestCase):
    def test_persistent_jobs(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"jobs.sqlite3"
            s=JobStore(path);j=s.create("render","Demo")
            s.update(j["id"],progress="started")
            with self.assertRaises(BusyError):s.create("plan")
            s.update(j["id"],state="done",video="/artifact/example/video")
            s2=JobStore(path)
            self.assertEqual(s2.get(j["id"])["state"],"done")
            self.assertEqual(s2.get(j["id"])["messages"],["started"])
            self.assertEqual(s2.list()[0]["title"],"Demo")
            with self.assertRaises(RuntimeError):s2.update(j["id"],state="failed")
    def test_restart_recovers_interrupted_jobs(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"jobs.sqlite3"
            j=JobStore(path).create("render","Interrupted")
            s=JobStore(path);self.assertEqual(s.get(j["id"])["state"],"interrupted")
            self.assertEqual(s.create("plan")["state"],"running")
    def test_exclusive_lock(self):
        with tempfile.TemporaryDirectory() as d:
            lock=Path(d)/"studio.lock"
            with DashboardLock(lock):
                with self.assertRaises(BusyError):
                    with DashboardLock(lock):pass
            with DashboardLock(lock):pass
    def test_explicit_cpu_backend_routes(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"config.json";p.write_text(json.dumps(config("cpu-visual")))
            cfg=load(p)
            raw={"title":"A test","style":"documentary","format":"square","shots":[{"id":"a","title":"A","narration":"An image.","route":"photo","prompt":"A real photograph."}]}
            self.assertEqual(needs(validate(raw),cfg),["asr","kokoro","sd15"])
            self.assertFalse(readiness(cfg)["sd15"]["ready"])
    def test_receipt_not_accepted_with_missing_weights(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);cfg=load()
            target=p/"verification"/"20260101-000000";target.mkdir(parents=True)
            (target/"report.json").write_text(json.dumps({"config_sha256":config_fingerprint(cfg),"tests":{"sd15":{"status":"passed"}}}))
            self.assertEqual(report_status(cfg,p)["sd15"]["state"],"setup_needed")
    def test_changed_checkpoint_invalidates_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);weight=p/"fake.gguf";weight.write_bytes(b"abc")
            cfg=load();cfg["gguf"]=str(weight)
            before=checkpoint_fingerprint(cfg,"gguf")
            weight.write_bytes(b"abcd")
            self.assertNotEqual(before,checkpoint_fingerprint(cfg,"gguf"))
    def test_model_manifest_pins(self):
        for repo,rev,names in MODELS.values():
            self.assertEqual(len(rev),40)
            self.assertTrue(names)
            self.assertTrue(all(".." not in Path(n).parts for n in names))

if __name__=="__main__":unittest.main()
