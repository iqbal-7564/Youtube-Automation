import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from studio.v9.brand import word_events
from studio.v9.sound import mix,pick_music
from studio.core import probe
from scripts import fetch_stock
import wave,json
import numpy as np

class EditingTests(unittest.TestCase):
    def test_word_highlight_keeps_spelling(self):
        shots=[{"id":"a","narration":"A well-known 3.5 metre wave."}]
        tokens=[{"shot_id":"a","start":i*.3,"end":i*.3+.25} for i in range(7)]
        ev=word_events(tokens,shots)
        self.assertEqual(ev[0][2],["A","well-known","3.5"])
        self.assertTrue(all(b>a for a,b,*_ in ev))
        self.assertTrue(all(ev[i][1]<=ev[i+1][0]+1e-9 for i in range(len(ev)-1)))
    def test_mix_with_and_without_music(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t)
            def tone(p,hz,sec):
                x=(np.sin(np.arange(int(sec*48000))*2*np.pi*hz/48000)*8000).astype("<i2")
                with wave.open(str(p),"wb") as f:f.setparams((1,2,48000,0,"NONE",""));f.writeframes(x.tobytes())
            tone(d/"v.wav",300,3);music=d/"music";music.mkdir();tone(music/"bed.wav",120,1)
            self.assertIsNone(pick_music("x",music))
            self.assertIsNone(mix(d/"v.wav",d/"a.wav",[1.0],3,"x",music))
            (music/"bed.license.txt").write_text("Test tone, operator owned")
            self.assertEqual(mix(d/"v.wav",d/"b.wav",[1.0],3,"x",music)["file"],"bed.wav")
            self.assertAlmostEqual(float(probe(d/"b.wav")["format"]["duration"]),3,places=2)
    def test_stock_catalog_and_failure_is_safe(self):
        video={"id":5,"duration":30,"url":"https://www.pexels.com/video/5/","user":{"name":"A"},"video_files":[{"file_type":"video/mp4","width":1080,"height":1920,"link":"https://example.com/a.mp4"}]}
        with tempfile.TemporaryDirectory() as t:
            d=Path(t);(d/"s.txt").write_text("Molten lava flows across volcanic rock.\n")
            with patch.object(fetch_stock,"search",return_value=[video]),patch.object(fetch_stock,"download",side_effect=lambda u,p:p.write_bytes(b"x")):
                self.assertEqual(fetch_stock.fetch(d/"s.txt",d,"k"),1)
            self.assertEqual(json.loads((d/"catalog.json").read_text())[0]["license"],"Pexels")
            with patch.object(fetch_stock,"search",side_effect=OSError("offline")):
                self.assertEqual(fetch_stock.fetch(d/"s.txt",d,"k"),0)
if __name__=="__main__":unittest.main()
