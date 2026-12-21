"""Fail-closed publication policy. No external dependencies."""
import os, json, re, hashlib, sqlite3, subprocess
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

BANNED = ('this fact will completely change how you see the world', 'most people never hear this', 'the evidence is undeniable', 'the incredible truth about', 'one of the world\'s most overlooked facts')

def normalized(text):
    return ' '.join(re.findall(r'\w+', text.lower()))

def similar(a,b):
    a,b=normalized(a),normalized(b)
    if not a or not b: return False
    x,y=set(a.split()),set(b.split())
    return SequenceMatcher(None,a,b).ratio() >= .82 or len(x&y)/len(x|y)>=.8

def history(logs):
    p=Path(logs)/'video_results.json'
    return json.loads(p.read_text()) if p.exists() else []

def validate_topic(topic, logs):
    title=topic.get('title','')
    if not title or 'fallback' in topic.get('source','').lower() or any(x in title.lower() for x in BANNED):
        raise ValueError('Generic or missing topic')
    if any(similar(title,r.get('title','')) for r in history(logs)):
        raise ValueError('Previously published topic')
    if not topic.get('wiki_summary') and not topic.get('article_url'):
        raise ValueError('No research evidence attached')

def validate_script(script,topic,logs=None):
    segs=script.get('segments',[])
    if not isinstance(segs,list) or not 3<=len(segs)<=6: raise ValueError('Invalid segments')
    texts=[s.get('text','').strip() for s in segs]
    if not all(texts) or segs[0].get('label')!='HOOK': raise ValueError('Missing narration or hook')
    text=' '.join(texts)
    if not 35<=len(text.split())<=75: raise ValueError('Narration outside word budget')
    if any(x in text.lower() for x in BANNED): raise ValueError('Generic fallback narration')
    if len(texts[0].split())>12: raise ValueError('Opening too long')
    if len(set(map(normalized,texts)))!=len(texts): raise ValueError('Repeated narration')
    if logs is not None and any(similar(texts[0],r.get('hook_text','')) for r in history(logs)):
        raise ValueError('Previously published hook')
    script['full_script']=text

def validate_timeline(timeline,visuals=False):
    if not 15<=timeline['total_duration_seconds']<=30: raise ValueError('Rendered narration outside 15–30 seconds')
    if timeline.get('profile')!='shorts': raise ValueError('Only Shorts enabled')
    if visuals and any(s.get('clip_type') not in ('video','image') or not s.get('visual_file') for s in timeline['scenes']):
        raise ValueError('Missing usable visual')

def validate_render(path):
    data=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)],timeout=30))
    video=next(s for s in data['streams'] if s['codec_type']=='video')
    if (video['width'],video['height'])!=(1080,1920) or not 15<=float(data['format']['duration'])<=30:
        raise ValueError('Invalid final export')
    if not any(s['codec_type']=='audio' for s in data['streams']): raise ValueError('Missing audio stream')

def publishing_enabled(): return os.getenv('VM_PUBLISH','0')=='1'

from contextlib import contextmanager

@contextmanager
def db(logs):
    c = sqlite3.connect(Path(logs) / 'publication.sqlite3')
    try:
        c.execute('CREATE TABLE IF NOT EXISTS uploads (fingerprint TEXT PRIMARY KEY, title TEXT, day TEXT, video_id TEXT)')
        with c:
            yield c
    finally:
        c.close()

def reserve_upload(topic,script,logs):
    if not publishing_enabled(): raise RuntimeError('Publishing disabled')
    fingerprint=hashlib.sha256(normalized(topic['title']).encode()).hexdigest()
    day=datetime.now(timezone.utc).date().isoformat()
    with db(logs) as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT COUNT(*) FROM uploads WHERE day=?',(day,)).fetchone()[0]>=2: raise RuntimeError('Daily upload limit')
        if any(similar(topic['title'],r[0]) for r in c.execute('SELECT title FROM uploads')): raise RuntimeError('Duplicate or unresolved upload')
        c.execute('INSERT INTO uploads VALUES (?,?,?,NULL)',(fingerprint,topic['title'],day))
    return fingerprint

def complete_upload(fingerprint,video_id,logs):
    with db(logs) as c: c.execute('UPDATE uploads SET video_id=? WHERE fingerprint=?',(video_id,fingerprint))
