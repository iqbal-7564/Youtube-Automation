import unittest,tempfile,wave,xml.etree.ElementTree as ET
from pathlib import Path
from vm_v2 import quality as q
from vm_v15 import engine as e,graphics as g
class Tests(unittest.TestCase):
 def test_kind(self):
  self.assertEqual(q.kind({'title':'Carbon cycle','line':'Carbon dioxide moves around the planet.'}),'carbon')
  self.assertEqual(q.kind({'title':'Leaf','line':'Photosynthesis uses sunlight.'}),'photosynthesis')
  self.assertEqual(q.kind({'title':'Carbonate shells','line':'Carbonate builds shells.'}),'carbonate')
 def test_art(self):
  for k in ('carbon','photosynthesis','carbonate','text','jet'):
   ET.fromstring('<svg>'+q.art(k,1,.5)+'</svg>')
 def test_bed(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'bed.wav';q.bed(p,1,[])
   with wave.open(str(p)) as w:self.assertFalse(any(w.readframes(w.getnframes())))
 def test_stock(self):
  self.assertEqual(e.stock_score('forest canopy',{'page':'https://example.com/ocean'}),0)
