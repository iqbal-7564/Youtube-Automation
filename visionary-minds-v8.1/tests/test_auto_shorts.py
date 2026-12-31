import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.select_short import DEFAULT_BANK, EXPECTED_CHANNEL, channel_titles, prepare, select, validate_bank
from scripts.render_short import script_lines
from studio.v5.spec import from_script


class AutomaticShortsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = json.loads(DEFAULT_BANK.read_text(encoding="utf-8"))

    def test_full_rotation_and_repeatable_retry(self):
        bank = validate_bank(self.bank)
        self.assertGreaterEqual(len(bank), 30)
        selected = [select(bank, run) for run in range(1, len(bank) + 1)]
        self.assertEqual(len({entry["topic_id"] for entry in selected}), len(bank))
        self.assertEqual(select(bank, 1)["topic_id"], select(bank, len(bank) + 1)["topic_id"])
        self.assertEqual(select(bank, 12), select(bank, 12))
        with self.assertRaises(ValueError):
            select(bank, 0)

    def test_history_skips_normalized_duplicate_titles(self):
        bank = self.bank[:3]
        existing = [bank[0]["title"].upper() + "! #Shorts", bank[1]["title"]]
        self.assertEqual(select(bank, 1, existing)["topic_id"], bank[2]["id"])
        self.assertEqual(select(bank, 4, existing)["topic_id"], bank[2]["id"])
        with self.assertRaisesRegex(ValueError, "No unused titles"):
            select(bank, 1, [entry["title"] for entry in bank])

    def test_channel_history_pagination_and_channel_identity(self):
        env = {"VM_FREE_TIER_CONFIRMED":"1", "YOUTUBE_CLIENT_ID":"test", "YOUTUBE_CLIENT_SECRET":"test", "YOUTUBE_REFRESH_TOKEN":"test"}
        channel = {"id":EXPECTED_CHANNEL, "contentDetails":{"relatedPlaylists":{"uploads":"uploads-test"}}}
        pages = [{"access_token":"test-token"}, {"items":[channel]}, {"items":[{"snippet":{"title":"Existing one"}}],"nextPageToken":"second"}, {"items":[{"snippet":{"title":"Existing two"}}]}]
        with patch.dict(os.environ, env), patch("scripts.select_short._json_request", side_effect=pages) as request:
            self.assertEqual(channel_titles(), ["Existing one", "Existing two"])
            self.assertEqual(request.call_count, 4)
        with patch.dict(os.environ, env), patch("scripts.select_short._json_request", side_effect=[{"access_token":"test"}, {"items":[{**channel,"id":"wrong"}]}]):
            with self.assertRaisesRegex(RuntimeError, "does not match"):
                channel_titles()

    def test_all_topics_work_with_the_actual_shorts_director(self):
        routes = set()
        for entry in self.bank:
            with self.subTest(topic=entry["id"]):
                script = script_lines("\n".join(entry["shots"]))
                plan = from_script(entry["title"], "documentary", "shorts", script, "adaptive")
                self.assertEqual(plan["format"], "shorts")
                self.assertEqual(len(plan["shots"]), len(entry["shots"]))
                self.assertTrue(any(s["route"] == "photo" for s in plan["shots"]))
                routes.update(s["route"] for s in plan["shots"])
        self.assertTrue({"photo", "diagram", "comparison"} <= routes)

    def test_output_artifacts(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            selected = prepare(DEFAULT_BANK, 2, folder)
            self.assertEqual((folder / "topic.txt").read_text().strip(), selected["title"])
            self.assertEqual((folder / "narration.txt").read_text().splitlines(), selected["shots"])
            self.assertEqual(json.loads((folder / "selection.json").read_text()), selected)
            self.assertFalse(selected["youtube_publishing"])

    def test_invalid_or_duplicate_entries_rejected(self):
        with self.assertRaises(ValueError):
            validate_bank([self.bank[0], self.bank[0]])
        with self.assertRaises(ValueError):
            validate_bank([{**self.bank[0], "shots": ["too short"]}])
        with self.assertRaises(ValueError):
            validate_bank([{**self.bank[0], "title": "invalid\nsecond line"}])


if __name__ == "__main__":
    unittest.main()
