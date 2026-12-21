import sys, tempfile, unittest, os, json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline/scripts'))
import v3_guard as g
class GuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.logs=Path(self.tmp.name)
    def tearDown(self): self.tmp.cleanup()
    def test_default_no_publish(self):
        with patch.dict(os.environ,{},clear=True): self.assertFalse(g.publishing_enabled())
    def test_duplicate_history(self):
        (self.logs/'video_results.json').write_text(json.dumps([{'title':'Venus rotates slowly'}]))
        with self.assertRaises(ValueError): g.validate_topic({'title':'Venus rotates slowly','wiki_summary':'evidence'},self.logs)
    def test_no_evidence(self):
        with self.assertRaises(ValueError): g.validate_topic({'title':'Ocean depths'},self.logs)
    def test_fallback(self):
        with self.assertRaises(ValueError): g.validate_script({'segments':[{'label':'HOOK','text':g.BANNED[0]},{'text':'word '*20},{'text':'other '*20}]},{})
    def test_good_script(self):
        s={'segments':[{'label':'HOOK','text':'Venus rotates incredibly slowly.'},{'text':'One rotation takes about two hundred and forty three Earth days.'},{'text':'Its orbit takes only about two hundred and twenty five Earth days.'},{'text':'That means a rotation lasts longer than its year.'}]}
        g.validate_script(s,{})
        self.assertIn('Venus',s['full_script'])
    def test_duration(self):
        for n in [14.9,30.1]:
            with self.assertRaises(ValueError): g.validate_timeline({'profile':'shorts','total_duration_seconds':n})
        g.validate_timeline({'profile':'shorts','total_duration_seconds':25})
    def test_black_visual(self):
        with self.assertRaises(ValueError): g.validate_timeline({'profile':'shorts','total_duration_seconds':25,'scenes':[{'clip_type':'black'}]},True)
    def test_reservations(self):
        with patch.dict(os.environ,{'VM_PUBLISH':'1'}):
            x=g.reserve_upload({'title':'Venus rotation'},{},self.logs)
            g.complete_upload(x,'example',self.logs)
            with self.assertRaises(RuntimeError): g.reserve_upload({'title':'Venus rotation'},{},self.logs)
            g.reserve_upload({'title':'Ocean pressure'},{},self.logs)
            with self.assertRaises(RuntimeError): g.reserve_upload({'title':'Animal biology'},{},self.logs)
if __name__=='__main__': unittest.main()
