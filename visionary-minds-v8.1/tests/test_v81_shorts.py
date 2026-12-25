import unittest
from unittest.mock import patch
from scripts.render_short import script_lines,check_short_result
from scripts.prepare_runner_models import valid
from pathlib import Path
import tempfile,hashlib
class ShortsTests(unittest.TestCase):
    def test_sentence_split_and_limits(self):
        self.assertEqual(script_lines("First open it. Then close it."),"First open it.\nThen close it.")
        self.assertEqual(script_lines("A short shot.\nAnother short shot."),"A short shot.\nAnother short shot.")
        with self.assertRaises(ValueError):script_lines(" ")
        with self.assertRaises(ValueError):script_lines("word "*27)
        with self.assertRaises(ValueError):script_lines(("word "*16+"\n")*20)
    def test_short_contract(self):
        report={"qa":{"passed":True},"preview":False,"resolution":[1080,1920],"fps":30,"alignment":{"method":"local-ASR-transcript-match"}}
        probe={"streams":[{"codec_type":"video","width":1080,"height":1920,"codec_name":"h264"},{"codec_type":"audio","codec_name":"aac"}],"format":{"duration":"25.2"}}
        with patch("scripts.render_short.probe",return_value=probe):
            self.assertEqual(check_short_result(report,"example.mp4")["seconds"],25.2)
        probe["format"]["duration"]="181"
        with patch("scripts.render_short.probe",return_value=probe):
            with self.assertRaises(RuntimeError):check_short_result(report,"example.mp4")
        report["preview"]=True
        with self.assertRaises(RuntimeError):check_short_result(report,"example.mp4")
    def test_pinned_checkpoint_verifier(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"test.bin";p.write_bytes(b"authorized fixture")
            meta={"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
            self.assertTrue(valid(p,meta));p.write_bytes(b"modified fixture__");self.assertFalse(valid(p,meta))
if __name__=="__main__":unittest.main()
