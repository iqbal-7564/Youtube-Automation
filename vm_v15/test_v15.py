import json,math,os,tempfile,unittest,wave
from pathlib import Path
from unittest.mock import patch
from vm_v15 import engine as e
from vm_v15 import online as o
class Tests(unittest.TestCase):
 def test_diagrams(self):
  for text,kind in [('Airway Pathway','respiratory'),('RSV virus','virus'),('Red blood cells','blood'),('Jet engine','jet'),('Plants','plant'),('Earthquake','quake'),('historical settlement','text')]: self.assertEqual(e.diagram(text),kind)
 def test_caption(self):
  values=e.caption_schedule('Air flows through your lungs.',4)
  self.assertEqual(values[-1]['end'],4);self.assertTrue(all(a['end']<b['end'] for a,b in zip(values,values[1:])))
 def test_visual_rejection(self):
  self.assertEqual(e.stock_score('respiratory virus infection',{'query':'respiratory virus infection','page':'https://example.com/coastal-ocean-view'}),0)
  self.assertGreater(e.stock_score('respiratory virus infection',{'tags':'respiratory virus infection'}),.65)
  self.assertEqual(e.select_visual({'title':'RSV virus','line':'Viral particles','query':'respiratory virus infection'},Path('.'),{'page':'https://example.com/coastal-ocean-view'},5)[1]['stock'],'rejected')
 def test_duplicate(self):
  self.assertTrue(o.duplicate('How jet engines work',['how jet engines work']))
  self.assertFalse(o.duplicate('How plants grow',['jet engine thrust']))
 def test_budget(self):
  class Q:
   MAX_TOKENS_MINUTE=8000
   def _estimate(self,p):return len(json.dumps(p['messages'],ensure_ascii=False).encode())+p['max_tokens']+128
  evidence=[{'id':str(i),'title':'x'*300,'excerpt':'é'*2000} for i in range(6)]
  prompt=o.bounded_plan_prompt(Q(),'topic',evidence)
  self.assertLess(len(prompt.encode())+2200,8000)
 def test_svg_caption_spaces_and_escaping(self):
  import xml.etree.ElementTree as ET
  from vm_v15.graphics import frame
  s={'title':'A & B','label':'<test>','kind':'text','index':0,'total':3,'timing':e.caption_schedule('Air travels down here.',3),'has_stock':False}
  svg=frame(s,1,3);ET.fromstring(svg);self.assertIn('&#160;',svg);self.assertIn('A &amp; B',svg)
 def test_bad_quote(self):
  with self.assertRaises(ValueError):e.validate({'scenes':[{'line':'a','title':'b','label':'c','query':'d','source_id':'1','quote':'bad'}]*3},[{'id':'1','excerpt':'different'}])
 def test_path(self):
  with self.assertRaises(ValueError):e.safe_asset(Path('.'),'../bad.mp4')
 def test_bed(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'a.wav';e.make_bed(p,1.2);self.assertAlmostEqual(e.wav_length(p),1.2)
 def test_mock_research(self):
  wiki={'query':{'pages':{'1':{'pageid':1,'title':'Lungs','fullurl':'https://en.wikipedia.org/wiki/Lung','extract':'Lungs help exchange oxygen.'}}}}
  pmc={'resultList':{'result':[{'id':'123','source':'MED','title':'Lungs and oxygen','abstractText':'Lungs help exchange oxygen.'}]}}
  with patch.object(o,'_get',side_effect=[wiki,pmc]):
   result,err=o.research('lungs oxygen');self.assertEqual(len(result),2);self.assertFalse(err)
if __name__=='__main__': unittest.main()
