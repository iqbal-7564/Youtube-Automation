import hashlib
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from scripts.schedule_upload import choose_slot, parse, iso, slot_key, ensure_future, already_claimed
from scripts import publish_short as publisher

UTC = timezone.utc


class PublishingTests(unittest.TestCase):
    def test_two_daily_pakistan_slots(self):
        early = parse("2026-12-26T02:45:00Z")
        late = parse("2026-12-26T08:45:00Z")
        self.assertEqual(iso(choose_slot("schedule","45 2 * * *",early,early)), "2026-12-26T07:00:00Z")
        self.assertEqual(iso(choose_slot("schedule","45 8 * * *",late,late)), "2026-12-26T13:00:00Z")
        self.assertEqual(slot_key(choose_slot("schedule","45 8 * * *",late,late)), "vm-youtube-slot-20261226T1300Z")

    def test_missed_slot_does_not_roll_to_tomorrow(self):
        created = parse("2026-12-26T02:45:00Z")
        with self.assertRaises(ValueError):
            choose_slot("schedule","45 2 * * *",created,parse("2026-12-26T07:01:00Z"))
        with self.assertRaises(ValueError):
            choose_slot("schedule","45 2 * * *",parse("2026-12-26T08:00:00Z"),parse("2026-12-26T08:00:00Z"))
        with self.assertRaises(ValueError):
            choose_slot("push","",created,created)

    def test_manual_next_slot_and_stable_rerun(self):
        created = parse("2026-12-26T04:00:00Z") # noon too close for full rendering budget
        self.assertEqual(iso(choose_slot("workflow_dispatch","",created,created)), "2026-12-26T13:00:00Z")
        self.assertEqual(choose_slot("workflow_dispatch","",created,created+timedelta(hours=2)),
                         choose_slot("workflow_dispatch","",created,created))
        with self.assertRaises(ValueError):
            choose_slot("workflow_dispatch","",created,parse("2026-12-27T04:00:00Z"))

    def test_github_claim_blocks_existing_slot(self):
        with patch("scripts.schedule_upload.github_json",return_value={"total_count":1}) as get:
            self.assertTrue(already_claimed("vm-youtube-slot-20261226T0700Z"))
            get.assert_called_once_with("actions/artifacts",{"name":"vm-youtube-slot-20261226T0700Z","per_page":1})
        with patch("scripts.schedule_upload.github_json",return_value={}):
            with self.assertRaises(RuntimeError):
                already_claimed("vm-youtube-slot-20261226T0700Z")

    def test_metadata_is_private_scheduled_and_disclosed(self):
        m = publisher.metadata({"title":"Science <lens>"},{"category":"technology","shots":["A camera gathers light."]},
                               "2026-12-26T07:00:00Z",False)
        self.assertEqual(m["status"]["privacyStatus"],"private")
        self.assertEqual(m["status"]["publishAt"],"2026-12-26T07:00:00Z")
        self.assertTrue(m["status"]["containsSyntheticMedia"])
        self.assertFalse(m["status"]["selfDeclaredMadeForKids"])
        self.assertIn("#Shorts",m["snippet"]["title"])
        self.assertNotIn("<",m["snippet"]["title"])
        self.assertIn("not documentary footage",m["snippet"]["description"])

    def test_digest_and_real_qa(self):
        with tempfile.TemporaryDirectory() as td:
            vid=Path(td)/"short.mp4";vid.write_bytes(b"test")
            sha=hashlib.sha256(b"test").hexdigest()
            future=(datetime.now(UTC)+timedelta(days=1)).replace(hour=7,minute=0,second=0,microsecond=0)
            claim={"slot_key":slot_key(future),"publish_at":iso(future),"status":"claimed_before_upload","video_sha256":sha}
            report={"sha256":sha,"preview":False,"injected_test_backend":False,"format":"shorts","published":False}
            with patch("scripts.publish_short.check_short_result") as qa:
                publisher.preflight(vid,report,claim);qa.assert_called_once()
                vid.write_bytes(b"changed")
                with self.assertRaises(RuntimeError): publisher.preflight(vid,report,claim)
                vid.write_bytes(b"test")
                with self.assertRaises(RuntimeError): publisher.preflight(vid,{**report,"injected_test_backend":True},claim)

    def test_reject_untrusted_upload_url(self):
        for url in ("http://www.googleapis.com/upload","https://www.googleapis.com.attacker.invalid/upload","https://user@www.googleapis.com/upload"):
            with self.assertRaises(RuntimeError):
                publisher.ensure_upload_url(url)
        publisher.ensure_upload_url("https://www.googleapis.com/upload/youtube/v3/videos?upload_id=example")

    def test_mock_resumable_upload_and_receipt(self):
        # Internet is not used. The session is a mock with the official response shape.
        future=(datetime.now(UTC)+timedelta(days=1)).replace(hour=13,minute=0,second=0,microsecond=0)
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);vid=d/"short.mp4";vid.write_bytes(b"test")
            sha=hashlib.sha256(b"test").hexdigest()
            report=d/"report.json";report.write_text(json.dumps({"title":"Camera test","sha256":sha,"preview":False,"injected_test_backend":False,"format":"shorts","published":False}))
            claim=d/"claim.json";claim.write_text(json.dumps({"slot_key":slot_key(future),"publish_at":iso(future),"status":"claimed_before_upload","video_sha256":sha}))
            receipt=d/"receipt.json"
            def response(status, payload=None, headers=None):
                r=Mock(status_code=status,headers=headers or {});r.json.return_value=payload or {};return r
            session=Mock()
            session.request.side_effect=[response(200,{"access_token":"fixture"}),
                response(200,headers={"Location":"https://www.googleapis.com/upload/youtube/v3/videos?upload_id=fixture"}),
                response(200,{"id":"abc123DEF45","status":{"privacyStatus":"private","publishAt":iso(future)}})]
            env={"YOUTUBE_CLIENT_ID":"test","YOUTUBE_CLIENT_SECRET":"test","YOUTUBE_REFRESH_TOKEN":"test","VM_FREE_TIER_CONFIRMED":"1","GITHUB_REF":"refs/heads/main"}
            with patch.dict(os.environ,env), patch("scripts.publish_short.check_short_result"):
                r=publisher.publish(vid,report,claim,None,receipt,session=session)
                self.assertTrue(r["schedule_confirmed"]);self.assertTrue(receipt.is_file())
                self.assertEqual(session.request.call_count,3)
                with self.assertRaises(RuntimeError):
                    publisher.publish(vid,report,claim,None,receipt,session=session)
                self.assertEqual(session.request.call_count,3)
            init=session.request.call_args_list[1]
            self.assertEqual(init.kwargs["json"]["status"]["privacyStatus"],"private")
            self.assertEqual(init.kwargs["json"]["status"]["publishAt"],iso(future))


if __name__ == "__main__":
    unittest.main()
