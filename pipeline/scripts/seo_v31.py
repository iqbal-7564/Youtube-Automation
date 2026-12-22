import re
import json
from pathlib import Path

STOP=set("really actually explained a an the of to in on and or is are do does did how why what when where who can could would will should for with from by it its this that your you be as at".split())
BAD=re.compile(r"\b(shocking|unbelievable|mind[- ]blowing|nobody told you|secrets?|facts 2025|changes everything)\b",re.I)

def words(text):
    text = re.sub(r"\boctopuses\b", "octopus", text, flags=re.I)
    return {w[:-1] if len(w)>3 and w.endswith('s') and not w.endswith(('ss','us','is')) else w for w in re.findall(r'[a-z]+',text.lower()) if w not in STOP}

def clean_title(title, seed):
    title=' '.join(title.strip().split())
    if '?' in title.rstrip('?') or title.count('?') > 1: return ''
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ,’'?-]*",title): return ''
    if not 3 <= len(title.split()) <= 10 or not 15 <= len(title) <= 60 or BAD.search(title): return ''
    if re.search(r'\d',title): return ''
    a,b=words(seed),words(title)
    if not a or len(a&b)/len(a)<0.75: return ''
    q=re.match(r'^(why|how|what|where|when|can|could|do|does|is|are)\b',seed,re.I)
    if q and not title.lower().startswith(q.group(1).lower()+' '): return ''
    if re.match(r'^(why|how|what|where|when|can|could|do|does|is|are)\b',title,re.I): title=title.rstrip('?')+'?'
    return title[0].upper()+title[1:] if len(title)<=60 else ''

def build_metadata(script,topic):
    title=topic['title']
    if clean_title(title,topic.get('seed',title))!=title: raise ValueError('SEO title rejected')
    narration=' '.join(s['text'] for s in script['segments'])
    narration=re.sub(r'\[[^\]]*\]','',narration)
    narration=' '.join(narration.split())
    if not words(title)&words(narration): raise ValueError('SEO subject absent from narration')
    # Use only fact-checked narration, not unverified AI metadata claims.
    core=' '.join(s['text'] for s in script['segments'] if s['label'] in ('CORE','PAYOFF'))
    core=' '.join(re.sub(r'\[[^\]]*\]','',core).split())
    if not core: raise ValueError('SEO summary missing')
    tags=[]
    def add(t):
        t=' '.join(t.lower().split())
        if 2<=len(t)<=70 and not BAD.search(t) and t not in tags and re.fullmatch(r"[a-z0-9 '’-]+",t):
            if sum(len(x)+(2 if ' ' in x else 0)+1 for x in tags+[t])<=480: tags.append(t)
    add(title.rstrip('?')); add(topic.get('seed',title).rstrip('?'))
    subject=words(title)
    for t in script.get('metadata',{}).get('tags',[]):
        if isinstance(t,str) and words(t)&subject and words(t)<=words(narration)|subject: add(t)
    for t in re.findall(r'[A-Za-z]+(?: [A-Za-z]+){0,2}',title.rstrip('?')):
        if words(t)&subject: add(t)
    add('Visionary Minds')
    category={'SPACE':'Astronomy','OCEAN':'OceanScience','SCIENCE':'Science','NATURE':'Nature','ANIMALS':'Animals'}.get(topic.get('intent'),'Science')
    hashtags=['#'+category,'#Shorts','#VisionaryMinds']
    description=title+'\n\n'+core+'\n\n'+' '.join(hashtags)
    if len(description.encode('utf-8'))>4900: raise ValueError('SEO description too long')
    return {'title':title,'description':description,'tags':tags}

def local_title(seed):
    text = ' '.join(seed.strip().split()).rstrip('?')
    text = re.sub(r'\b(?:really|actually|explained|science explained)\s*$', '', text, flags=re.I).strip()
    text = re.sub(r'\b(?:really|actually|explained)\s*$', '', text, flags=re.I).strip()
    if not re.match(r'^(why|how|what|where|when|can|could|do|does|is|are)\b', text, re.I):
        if re.fullmatch(r"[a-zA-Z]+(?: [a-zA-Z]+){0,2}", text):
            text = ("What are " if text.endswith("s") else "What is ") + text
        else:
            return ""
    text = re.sub(
        r"^how big is the universe(?:\s+really)?(?:\s+is)?$",
        "How big is the universe",
        text,
        flags=re.I
    )
    text = re.sub(
        r"^how volcanoes create new land$",
        "How do volcanoes create new land",
        text,
        flags=re.I
    )
    text = re.sub(r"\b(do|are) octopus\b", r"\1 octopuses", text, flags=re.I)
    return clean_title(text, seed)
