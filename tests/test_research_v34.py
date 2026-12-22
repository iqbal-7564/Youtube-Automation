import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"pipeline/scripts"))
from research_v34 import passages
from seo_v31 import local_title
class ResearchTests(unittest.TestCase):
    def test_wrong_aspect(self):
        self.assertFalse(passages("how do octopus see the world", "Octopus anatomy includes eight arms and a soft body. Octopus behaviour includes hunting and hiding in rocky shelters."))
    def test_right_aspect(self):
        self.assertTrue(passages("how do octopus see the world", "Octopus eyes contain a lens that focuses light onto the retina. Octopus vision relies on photoreceptors that respond to light."))
    def test_grammar(self):
        self.assertEqual(local_title("how do octopus see the world"),"How do octopuses see the world?")
