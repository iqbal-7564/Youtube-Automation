"""Question-focused lexical evidence retrieval; not a truth classifier."""
import re, logging, html
import requests
log=logging.getLogger(__name__)
STOP=set("what why how when where which who do does did is are was were the a an of in on at to for and or with by from that really actually explained science world ever found discovered has have can could would will should it its their they".split())
GROUPS=[("see sight vision visual eye eyes eyesight perception photoreceptor retina", "vision"), ("big size scale diameter width large", "size"), ("deep deepest depth abyss hadal", "depth"), ("erupt eruption eruptions magma lava volcanic", "eruption"), ("dream dreams dreaming rem", "dream"), ("octopus octopuses octopods", "octopus"), ("tall tallest height elevation high highest", "height")]
MAP={w:key for group,key in GROUPS for w in group.split()}
def terms(text):
    return {MAP.get(w,w[:-1] if len(w)>4 and w.endswith('s') and not w.endswith(('ss','us','is')) else w) for w in re.findall(r'[a-z]+',text.lower()) if w not in STOP}
def passages(question, extract):
    required=terms(question)
    if not required: return ''
    ranked=[]
    for i,s in enumerate(re.split(r'(?<=[.!?])\s+', ' '.join(extract.split()))):
        if not 45<=len(s)<=650: continue
        overlap=terms(s)&required
        if len(overlap)<min(2,len(required)): continue
        if len(overlap)/len(required)<0.6: continue
        if not (required & {'vision','size','depth','eruption','dream','height'}) <= overlap: continue
        ranked.append((len(overlap),i,s))
    chosen=[]; size=0
    for _,i,s in sorted(ranked,key=lambda x:(-x[0],x[1])):
        if size+len(s)+1<=1800 and s not in [v for _,v in chosen]:
            chosen.append((i,s)); size+=len(s)+1
    return ' '.join(s for _,s in sorted(chosen)) if len(chosen)>=2 else ''
def scientific_search(question):
    query=' AND '.join(sorted(terms(question)))
    if not query: return ''
    try:
        r=requests.get('https://www.ebi.ac.uk/europepmc/webservices/rest/search',params={'query':query,'format':'json','resultType':'core','pageSize':5},timeout=8)
        if not r.ok: return ''
        for item in r.json().get('resultList',{}).get('result',[]):
            if item.get('pubType','').lower().find('retract')>=0: continue
            abstract=html.unescape(re.sub(r'<[^>]+>',' ',item.get('abstractText') or ''))
            evidence=passages(question,abstract)
            if evidence:
                log.info('Europe PMC evidence: %s %s',item.get('source'),item.get('id'))
                return evidence
    except Exception as exc: log.warning('Scientific search unavailable: %s',type(exc).__name__)
    return ''
