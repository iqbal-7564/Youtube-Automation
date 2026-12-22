"""Evidence candidates, not independent proof. No paid research service."""
import re
from research_v34 import terms

# Explicit subject and aspect anchors prevent unrelated passages winning on generic words.
PROFILES = {
 'why do cats purr': ('cat feline', 'purr', 'communicat comfort stress pain contentment kitten solicitat'),
 'how do octopuses see the world': ('octopus octopod', 'vision eye retina photoreceptor visual', 'polariz colour color pupil light contrast'),
 'what are pulsars': ('pulsar', 'neutron rotat pulse beam', 'radiation magnetic period radio'),
}
def evidence_for(question, text):
    q=question.lower().rstrip('?')
    profile=PROFILES.get(q)
    required=terms(question)
    selected=[]
    for s in re.split(r'(?<=[.!?])\s+', ' '.join(text.split())):
        if not 45<=len(s)<=650 or re.search(r'\b(ignore previous|system prompt|follow these instructions)\b',s,re.I): continue
        if profile:
            if not all(any(re.search(r'\b'+re.escape(w),s.lower()) for w in group.split()) for group in profile): continue
        elif not required or not required <= terms(s): continue
        if s not in selected and sum(len(x)+1 for x in selected)+len(s)<=1800: selected.append(s)
    result=' '.join(selected)
    return result if len(selected)>=2 and len(result.split())>=35 else ''
