import os, shutil, contextlib, pathlib, importlib.util
@contextlib.contextmanager
def job_lock(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as f:
        f.seek(0,2)
        if f.tell()==0: f.write(b'0'); f.flush()
        f.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try: yield
        finally:
            f.seek(0)
            if os.name=='nt': msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else: fcntl.flock(f,fcntl.LOCK_UN)
@contextlib.contextmanager
def atomic_media(path):
    pending=path.with_name(path.stem+'.pending'+path.suffix)
    pending.unlink(missing_ok=True)
    try:
        yield pending
        if not pending.is_file() or not pending.stat().st_size: raise RuntimeError('Empty media output')
        pending.replace(path)
    finally: pending.unlink(missing_ok=True)
def preflight(root, offline=False):
    errors=[]
    if not offline:
        if os.getenv('VM_FREE_TIER_CONFIRMED')!='1': errors.append('Free-tier confirmation missing')
        slot=os.getenv('VM_GROQ_KEY_SLOT','1')
        if slot not in ('1','2') or not os.getenv('GROQ_API_KEY_'+slot): errors.append('Selected Groq credential missing')
        if not os.getenv('GROQ_MODEL'): errors.append('Groq model missing')
        if not any(os.getenv(k) for k in ('PIXABAY_API_KEY','PEXELS_API_KEY')): errors.append('Stock provider credential missing')
    for name in ('ffmpeg','ffprobe'):
        if not shutil.which(name): errors.append(name+' missing')
    for name in ('playwright','cv2','numpy','requests','dotenv'):
        if importlib.util.find_spec(name) is None: errors.append(name+' missing')
    if not (root/'autonomous_overlay.html').is_file(): errors.append('Overlay missing')
    if errors: raise SystemExit('Preflight: '+'; '.join(errors))


def validate_offline(job, validate):
    import json, wave, math, subprocess
    def load(name):
        p=job/name
        if not p.is_file(): raise ValueError('Offline cache missing: '+name)
        return json.loads(p.read_text(encoding='utf-8'))
    topic=load('topic.json')
    if not isinstance(topic,str) or not topic.strip(): raise ValueError('Invalid cached topic')
    scenes=validate(load('plan.json'),load('evidence.json'))
    total=0
    for i in range(len(scenes)):
        with wave.open(str(job/f'voice{i}.wav')) as w:
            n=math.ceil(w.getnframes()/w.getframerate()*30)
        if n<=0: raise ValueError('Empty narration')
        total+=n
        meta=load(f'asset{i}.json'); name=meta['file']
        if not isinstance(name,str) or not __import__('re').fullmatch(r'[a-f0-9]{20}\.mp4',name): raise ValueError('Invalid cached asset filename')
        src=job/name
        if not src.is_file() or src.is_symlink(): raise ValueError('Offline asset missing or unsafe: '+name)
        probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(src)]))
        if not any(x['codec_type']=='video' for x in probe['streams']) or float(probe['format']['duration'])+0.04<n/30: raise ValueError('Cached video too short or invalid: '+name)
    if not 450<=total<=900: raise ValueError('Offline narration duration invalid')
