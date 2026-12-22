import sys, unittest, json, tempfile, os
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline/scripts'))
import research_v4 as r, script_v4 as s, seo_v31 as seo
class V4Tests(unittest.TestCase):
 def test_title(self):
    self.assertEqual(seo.local_title('pulsars'),'What are pulsars?')
 def test_wrong_aspect(self):
    self.assertFalse(r.evidence_for('Why do cats purr?', 'Cats purr in many contexts. Monkeys purr during social interactions. Cats have fur and sharp claws.'))
 def test_evidence(self):
    self.assertTrue(r.evidence_for('Why do cats purr?', 'Cats may purr during social communication with their kittens and with familiar humans in a variety of situations. Domestic cats may also purr during stressful situations or when experiencing pain, so the sound alone does not establish that an animal is content.'))
 def test_assembly(self):
    topic={'title':'What are pulsars?'}
    raw=json.dumps(dict(hook='Pulsars are cosmic clocks.',tension='Their pulses can arrive at remarkably regular intervals.',core='A pulsar is a rotating neutron star that emits beams of radiation into space.',payoff='We detect pulses when those beams sweep across our line of sight.'))
    result=s.assemble(raw,topic)
    self.assertEqual([x['label'] for x in result['segments']],list(s.LABELS))
    self.assertEqual(seo.build_metadata(result,topic)['title'],topic['title'])
 def test_bad_response(self):
    with self.assertRaises(ValueError): s.assemble('{}',{'title':'What are pulsars?'})
 def test_review_required(self):
    class Response:
        def raise_for_status(self): pass
        def json(self): return {'choices':[{'finish_reason':'stop','message':{'content':json.dumps(dict(hook='Pulsars are cosmic clocks.',tension='Their pulses can arrive at remarkably regular intervals.',core='A pulsar is a rotating neutron star that emits beams of radiation into space.',payoff='We detect pulses when those beams sweep across our line of sight.'))}}]}
    with patch.dict(os.environ,{'GROQ_API_KEY_1':'offline'}),patch.object(s,'post',return_value=Response()) as call:
        with self.assertRaises(RuntimeError): s.generate({'title':'What are pulsars?','wiki_summary':'fixture'},None,lambda *a:{'has_issues':True})
        self.assertEqual(call.call_count,2)
