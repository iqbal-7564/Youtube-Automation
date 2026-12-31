import hashlib
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from scripts.schedule_upload import resolve_scheduled_slot, choose_slot, parse, iso, slot_key, ensure_future, already_claimed, prepare, claim, manual_key, validate_publication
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

    def test_delayed_creation_reserves_next_slot_but_stale_rerun_fails(self):
        created = parse("2026-12-30T16:29:00Z")
        slot = resolve_scheduled_slot("schedule", "45 8 * * *", created, created)
        self.assertEqual(iso(slot), "2026-12-31T07:00:00Z")
        self.assertEqual(slot_key(slot), "vm-youtube-slot-20261231T0700Z")
        on_time = parse("2026-12-30T02:45:00Z")
        self.assertEqual(iso(resolve_scheduled_slot("schedule", "45 2 * * *", on_time, on_time)), "2026-12-30T07:00:00Z")
        with self.assertRaises(ValueError):
            resolve_scheduled_slot("schedule", "45 8 * * *", created, parse("2026-12-31T07:01:00Z"))
        with self.assertRaises(ValueError):
            resolve_scheduled_slot("schedule", "45 2 * * *", on_time, parse("2026-12-30T07:01:00Z"))
        with self.assertRaises(ValueError):
            resolve_scheduled_slot("schedule", "unknown", created, created)

    def test_manual_run_uses_independent_claim_and_never_consumes_schedule(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, {
                "GITHUB_RUN_ID":"42","GITHUB_REF":"refs/heads/main",
                "GITHUB_EVENT_NAME":"workflow_dispatch", "GITHUB_OUTPUT":""}):
            dest=Path(td)/"slot.json"
            run={"id":42,"created_at":"2026-12-25T16:40:00Z","event":"workflow_dispatch"}
            with patch("scripts.schedule_upload.github_json",return_value=run), patch("scripts.schedule_upload.already_claimed", return_value=False) as exists:
                result=prepare(dest,"workflow_dispatch","")
                self.assertEqual(result["publication_mode"],"manual")
                self.assertIsNone(result["publish_at"])
                self.assertEqual(result["slot_key"],manual_key("42"))
                self.assertTrue(result["proceed"])
                exists.assert_called_once_with("vm-youtube-manual-42")
                self.assertEqual(validate_publication(result),"manual")
                report=Path(td)/"report.json";report.write_text(json.dumps({"sha256":"a"*64}))
                claimed=Path(td)/"claim.json";claim(dest,report,claimed)
                self.assertEqual(json.loads(claimed.read_text())["status"],"claimed_before_upload")
            with patch("scripts.schedule_upload.github_json",return_value=run), patch("scripts.schedule_upload.already_claimed",return_value=True):
                self.assertFalse(prepare(dest,"workflow_dispatch","")["proceed"])
            with patch.dict(os.environ,{"GITHUB_RUN_ID":"43"}):
                with self.assertRaises(RuntimeError):validate_publication(result)
            with patch.dict(os.environ,{"GITHUB_EVENT_NAME":"schedule"}):
                with self.assertRaises(RuntimeError):validate_publication(result)

    def test_manual_public_metadata_and_visibility_gate(self):
        m=publisher.metadata({"title":"Camera"},{},None,False)
        self.assertEqual(m["status"]["privacyStatus"],"public")
        self.assertNotIn("publishAt",m["status"])
        with patch.dict(os.environ,{"GITHUB_EVENT_NAME":"workflow_dispatch"}):
            publisher.validate_upload_status(m["status"])
        with patch.dict(os.environ,{"GITHUB_EVENT_NAME":"schedule"}):
            with self.assertRaises(RuntimeError):publisher.validate_upload_status(m["status"])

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
        self.assertIn("#MindBlownFacts",m["snippet"]["description"])
        self.assertIn("MindBlownFacts",m["snippet"]["tags"])
        self.assertNotIn("VisionaryMinds",m["snippet"]["description"])
        self.assertNotIn("Visionary Minds",m["snippet"]["tags"])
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

    def test_mock_immediate_public_upload_no_publish_at(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);vid=d/"short.mp4";vid.write_bytes(b"test")
            sha=hashlib.sha256(b"test").hexdigest()
            report=d/"report.json";report.write_text(json.dumps({"title":"Manual test","sha256":sha,"preview":False,"injected_test_backend":False,"format":"shorts","published":False}))
            claimfile=d/"claim.json";claimfile.write_text(json.dumps({"publication_mode":"manual","run_id":"42","slot_key":manual_key("42"),"publish_at":None,"status":"claimed_before_upload","video_sha256":sha}))
            receipt=d/"receipt.json"
            def response(status,payload=None,headers=None):
                r=Mock(status_code=status,headers=headers or {});r.json.return_value=payload or {};return r
            session=Mock()
            session.request.side_effect=[response(200,{"access_token":"fixture"}),
                response(200,headers={"Location":"https://www.googleapis.com/upload/youtube/v3/videos?upload_id=fixture"}),
                response(200,{"id":"abc123DEF45","status":{"privacyStatus":"public"}})]
            env={"YOUTUBE_CLIENT_ID":"test","YOUTUBE_CLIENT_SECRET":"test","YOUTUBE_REFRESH_TOKEN":"test","VM_FREE_TIER_CONFIRMED":"1","GITHUB_REF":"refs/heads/main","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ID":"42"}
            with patch.dict(os.environ,env), patch("scripts.publish_short.check_short_result"):
                r=publisher.publish(vid,report,claimfile,None,receipt,session=session)
                self.assertTrue(r["public_upload_confirmed"]);self.assertFalse(r["schedule_confirmed"])
                self.assertIsNone(r["publication_at"])
                self.assertEqual(session.request.call_count,3)
                self.assertEqual(session.request.call_args_list[1].kwargs["json"]["status"]["privacyStatus"],"public")
                self.assertNotIn("publishAt",session.request.call_args_list[1].kwargs["json"]["status"])
                with self.assertRaises(RuntimeError):publisher.publish(vid,report,claimfile,None,receipt,session=session)
                self.assertEqual(session.request.call_count,3)


if __name__ == "__main__":
    unittest.main()
