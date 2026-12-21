import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"pipeline/scripts"))
from seo_v31 import clean_title, build_metadata
class SEOTests(unittest.TestCase):
    def test_titles(self):
        self.assertEqual(clean_title("How Do Black Holes Form?","how do black holes form"),"How Do Black Holes Form?")
        self.assertFalse(clean_title("Why Black Holes Exist? 🚀","why black holes exist"))
        self.assertFalse(clean_title("How Do Stars Form?","how do black holes form"))
        self.assertFalse(clean_title("Why Do Black Holes Form?","how do black holes form"))
    def test_metadata(self):
        topic={"title":"How Do Black Holes Form?","seed":"how do black holes form","intent":"SPACE"}
        script={"segments":[{"label":"CORE","text":"Black holes can form when massive stars collapse."},{"label":"PAYOFF","text":"Gravity compresses the core."}],"metadata":{"tags":["black holes","facts 2025","black holes diamonds"]}}
        m=build_metadata(script,topic)
        self.assertEqual(m["title"],topic["title"])
        self.assertNotIn("facts 2025",m["tags"])
        self.assertNotIn("black holes diamonds",m["tags"])
        self.assertIn("massive stars collapse",m["description"])
        self.assertIn("#Shorts",m["description"])
