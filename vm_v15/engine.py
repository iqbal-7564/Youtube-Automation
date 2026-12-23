"""Visionary Minds 1.5. Additive, local-first educational video renderer."""
from __future__ import annotations
import argparse, json, math, os, pathlib, re, shutil, struct, subprocess, tempfile, wave
from urllib.parse import urlsplit, unquote

HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parent
FPS=30
W,H=1080,1920
os.environ['VM_PUBLISH']='0'
STOP=set('a an the of in to for on and or by is are as with from into how what why it its this that at through your you can which about more'.split())
TEMPLATES={
 'respiratory': r'\b(lung[s]?|respiratory|trachea|airway[s]?|bronch[\w]*|breath[\w]*|alveol[\w]*)\b',
 'blood':r'\b(blood|erythrocyte[s]?|hemoglobin|haemoglobin|red cells?)\b',
 'virus':r'\b(virus[\w]*|viral|rsv|virion[s]?)\b',
 'heart':r'\b(heart|ventricle[s]?|atrium|atria|cardiac)\b',
 'jet':r'\b(jet engine[s]?|turbofan[s]?|compressor[s]?|turbine[s]?|thrust)\b',
 'orbit':r'\b(orbit[s]?|planet[s]?|solar system)\b',
 'volcano':r'\b(volcano[\w]*|magma|lava|eruption[s]?)\b',
 'plant':r'\b(photosynthesis|chlorophyll|chloroplast[s]?|plant[s]?)\b',
 'quake':r'\b(earthquake[s]?|seismic|tectonic plates?|fault line[s]?)\b',
 'chip':r'\b(microchip[s]?|transistor[s]?|semiconductor[s]?|integrated circuit[s]?)\b'
}

def tokens(s): return set(re.findall(r'[a-z0-9]+',s.lower()))-STOP
def diagram(s):
    # Specific subjects take precedence over a broadly worded topic.
    for k in ('virus','blood','heart','jet','volcano','quake','plant','chip','orbit','respiratory'):
        if re.search(TEMPLATES[k],s,re.I): return k
    return 'text'
def save(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_name(p.name+'.tmp'); t.write_text(json.dumps(d,indent=2,ensure_ascii=False),encoding='utf-8'); t.replace(p)
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def run(*a, capture=False):
    cmd=list(map(str,a))
    if pathlib.Path(cmd[0]).stem.lower()=='ffmpeg': cmd[1:1]=['-nostdin','-hide_banner']
    return subprocess.run(cmd,check=True,stdin=subprocess.DEVNULL,capture_output=capture)
def probe(p):
    return json.loads(run('ffprobe','-v','error','-protocol_whitelist','file,pipe','-show_streams','-show_format','-of','json',p,capture=True).stdout)
def safe_asset(folder,name):
    if not isinstance(name,str) or not re.fullmatch(r'[a-zA-Z0-9_-]+\.mp4',name): raise ValueError('Unsafe cached asset filename')
    p=folder/name
    if not p.is_file() or p.is_symlink(): raise ValueError('Missing cached footage: '+name)
    return p
def wav_length(p):
    with wave.open(str(p)) as w:
        if not w.getnframes(): raise ValueError('Empty narration')
        return w.getnframes()/w.getframerate()
def validate(plan,evidence):
    sources={str(e['id']):e for e in evidence}
    scenes=plan['scenes']
    if not 3<=len(scenes)<=6: raise ValueError('Expected 3–6 scenes')
    words=0
    for s in scenes:
        for k in ('line','query','title','label','source_id','quote'):
            if not isinstance(s.get(k),str) or not s[k].strip(): raise ValueError('Missing scene field '+k)
        e=sources.get(s['source_id'])
        if not e or s['quote'] not in e['excerpt']: raise ValueError('Unmatched evidence quote')
        if len(s['line'])>160 or len(s['title'])>48 or len(s['label'])>48: raise ValueError('Scene text too long')
        words+=len(s['line'].split())
    if not 30<=words<=75: raise ValueError('Expected 30–75 narration words')
    return scenes
def evidence_audit(scenes,evidence):
    source={str(e['id']):e for e in evidence}
    out=[]
    for s in scenes:
        q=tokens(s['quote']); a=tokens(s['line']); overlap=len(a&q)/max(1,len(a))
        e=source[s['source_id']]
        corroboration=[x['id'] for x in evidence if urlsplit(x.get('url','')).netloc!=urlsplit(e.get('url','')).netloc and len(a&tokens(x['excerpt']))/max(1,len(a))>=.5]
        out.append({'source_id':s['source_id'],'source_url':e.get('url'),'exact_quote':True,'lexical_overlap':round(overlap,3),'independent_domain_candidate_ids':corroboration,'status':'human fact check required; overlap is not entailment'})
    return out
def caption_schedule(line,duration):
    words=line.split(); weights=[max(2,len(re.sub(r'\W','',w)))+ (2 if w.endswith((',', '.', '?','!')) else 0) for w in words]
    ends=[]; cumulative=0
    for w,n in zip(words,weights):
        cumulative+=n; ends.append({'word':w,'end':duration*cumulative/sum(weights)})
    return ends
def stock_score(query,meta):
    # Never treat our own submitted search query as proof of relevance.
    tags=meta.get('tags','')
    if isinstance(tags,list): tags=' '.join(map(str,tags))
    slug=unquote(urlsplit(meta.get('page','')).path).replace('-',' ')
    q=tokens(query); a=tokens(str(tags)+' '+slug)
    score=len(q&a)/max(1,len(q))
    return score if q and len(q&a)>=min(2,len(q)) else 0.0
def green_fraction(p,seconds):
    raw=run('ffmpeg','-v','error','-ss',str(seconds),'-protocol_whitelist','file,pipe','-i',p,'-frames:v','1','-vf','scale=96:96','-pix_fmt','rgb24','-f','rawvideo','pipe:1',capture=True).stdout
    if len(raw)!=96*96*3: raise ValueError('Cannot decode stock sample')
    return sum(g>100 and g>1.45*r and g>1.45*b for r,g,b in zip(raw[::3],raw[1::3],raw[2::3]))/(96*96)
def select_visual(s,folder,meta,duration):
    kind=diagram(s['title']+' '+s['line'])
    record={'diagram':kind,'stock':'rejected','reason':'no independently descriptive metadata','metadata_score':0}
    if meta:
        score=stock_score(s['query'],meta); record['metadata_score']=round(score,3)
        if score>=.65:
            try:
                p=safe_asset(folder,meta['file']); pr=probe(p)
                if not any(x['codec_type']=='video' for x in pr['streams']) or float(pr['format']['duration'])<duration: raise ValueError('Footage too short')
                green=max(green_fraction(p,t) for t in (0,duration/2,max(0,duration-.2)))
                record['green_fraction']=round(green,3)
                if green>.38: raise ValueError('Green-dominant sample; rejected conservatively')
                record.update(stock='candidate',reason='metadata and color checks passed; semantics not verified',page=meta.get('page'),provider=meta.get('provider'))
                # No unattended use of merely metadata-matched footage: only advisory.
                return kind,record,p
            except (ValueError,KeyError,OSError,subprocess.SubprocessError) as e: record['reason']=str(e)[:180]
    return kind,record,None

def make_bed(path,seconds,cuts=()):
    # Original quiet ambient tones and short transition accents; no external asset.
    rate=24000; n=round(seconds*rate)
    with wave.open(str(path),'wb') as f:
        f.setparams((1,2,rate,0,'NONE',''))
        data=bytearray()
        for i in range(n):
            t=i/rate; env=min(1,t/.5,max(0,(seconds-t)/.6))
            val=env*(.38*math.sin(2*math.pi*110*t)+.21*math.sin(2*math.pi*164.81*t)+.12*math.sin(2*math.pi*220*t))*(.7+.3*math.sin(2*math.pi*.22*t))
            for cut in cuts:
                delta=t-cut
                if 0<=delta<.18:
                    val+=.20*math.sin(2*math.pi*(440*delta+400*delta*delta))*math.sin(math.pi*delta/.18)**2
            data.extend(struct.pack('<h',round(1400*val)))
        f.writeframes(data)

def render_scene(s,kind,voice,stock,out,frames,index,total):
    from vm_v15.graphics import frame
    duration=frames/FPS
    scene={**s,'kind':kind,'index':index,'total':total,'timing':caption_schedule(s['line'],wav_length(voice)),'has_stock':bool(stock)}
    with tempfile.TemporaryDirectory(prefix='vm15-') as d:
        d=pathlib.Path(d)
        decoders=run('ffmpeg','-decoders',capture=True).stdout.decode(errors='replace')
        svg_decoder='librsvg' in decoders
        if svg_decoder:
            for i in range(frames):
                (d/f'{i:05}.svg').write_text(frame(scene,i/FPS,duration),encoding='utf-8')
            image_pattern=d/'%05d.svg'
            image_input=['-c:v','librsvg','-framerate','30','-i',image_pattern]
        else:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=shutil.which('chromium') or None,args=['--disable-background-networking','--no-sandbox'])
                page=browser.new_page(viewport={'width':1080,'height':1920},device_scale_factor=1,service_workers='block')
                page.route('**/*',lambda route:route.abort())
                page.set_content('<body style="margin:0;background:transparent"></body>')
                for i in range(frames):
                    page.evaluate('svg=>document.body.innerHTML=svg',frame(scene,i/FPS,duration))
                    page.screenshot(path=str(d/f'{i:05}.png'),omit_background=True,animations='disabled')
                browser.close()
            image_input=['-framerate','30','-i',d/'%05d.png']
        pending=out.with_suffix('.pending.mp4')
        try:
            common=['-c:v','libx264','-preset','fast','-crf','19','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-ac','2','-t',str(duration)]
            if stock:
                # Slot is shown only via explicit human opt-in; dim, center-cropped footage below text.
                run('ffmpeg','-v','error','-y','-protocol_whitelist','file,pipe','-i',stock,*image_input,'-protocol_whitelist','file,pipe','-i',voice,'-filter_complex_threads','1','-filter_complex','[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,setsar=1[b];[b][1:v]overlay=shortest=1[v];[2:a]apad[a]','-map','[v]','-map','[a]',*common,pending)
            else:
                run('ffmpeg','-v','error','-y',*image_input,'-protocol_whitelist','file,pipe','-i',voice,'-map','0:v','-map','1:a','-af','apad',*common,pending)
            pending.replace(out)
        finally: pending.unlink(missing_ok=True)

def assemble(parts,output,report):
    folder=parts[0].parent
    listing=folder/'concat-v15.txt'; listing.write_text(''.join("file '"+p.name+"'\n" for p in parts),encoding='ascii')
    durations=[float(probe(p)['format']['duration']) for p in parts]; duration=sum(durations)
    bed=folder/'ambient.wav';make_bed(bed,duration,[sum(durations[:i]) for i in range(1,len(durations))])
    pending=output.with_suffix('.pending.mp4')
    try:
        run('ffmpeg','-v','error','-y','-f','concat','-safe','1','-i',listing,'-i',bed,'-filter_complex_threads','1','-filter_complex','[0:a]aresample=48000,volume=1.0[v];[1:a]aresample=48000,volume=0.38[m];[v][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=7[a]','-map','0:v','-map','[a]','-c:v','copy','-c:a','aac','-ar','48000','-movflags','+faststart',pending)
        pr=probe(pending); v=next(x for x in pr['streams'] if x['codec_type']=='video')
        qc=run('ffmpeg','-i',pending,'-vf','blackdetect=d=0.5:pix_th=0.10','-af','ebur128=peak=true','-f','null','-',capture=True).stderr.decode(errors='replace')
        peaks=re.findall(r'Peak:\s*(-?[\d.]+) dBFS',qc); peak=float(peaks[-1]) if peaks else None
        loud=re.findall(r'\bI:\s*(-?[\d.]+) LUFS',qc); integrated=float(loud[-1]) if loud else None
        passed=(v['width']==W and v['height']==H and v['r_frame_rate']=='30/1' and 15<=float(pr['format']['duration'])<=30.5 and any(x['codec_type']=='audio' for x in pr['streams']) and 'black_start:' not in qc and peak is not None and peak<=-0.9 and integrated is not None and -20<=integrated<=-12)
        report.update(technical_pass=passed,probe=pr,true_peak_dbfs=peak,integrated_lufs=integrated,publish=False)
        save(output.with_suffix('.report.json'),report)
        if not passed: raise RuntimeError('Technical QC failed; see report')
        pending.replace(output)
    finally: pending.unlink(missing_ok=True)
    print('V1.5 VIDEO:',output,flush=True)

def produce(source,job,output,allow_stock=False,voice_provider='cached'):
    topic=read(source/'topic.json'); plan=read(source/'plan.json'); evidence=read(source/'evidence.json')
    scenes=validate(plan,evidence)
    if not isinstance(topic,str) or not topic.strip(): raise ValueError('Invalid topic')
    durations=[wav_length(source/f'voice{i}.wav') for i in range(len(scenes))]
    frames=[math.ceil(d*FPS) for d in durations]
    if not 450<=sum(frames)<=900: raise ValueError('Narration duration must be 15–30 seconds')
    if output.exists() or output.with_suffix('.report.json').exists(): raise FileExistsError('Choose a new output name')
    job.mkdir(parents=True,exist_ok=False); output.parent.mkdir(parents=True,exist_ok=True)
    report={'version':'1.5','topic':topic,'voice_provider':voice_provider,'caption_timing':'estimated from word lengths; not forced alignment','evidence':evidence,'plan':plan,'claim_review':evidence_audit(scenes,evidence),'visuals':[],'publish':False,'editorial_status':'human review required','sound':'original synthesized ambient bed with scene accents'}
    parts=[]
    for i,s in enumerate(scenes):
        meta=read(source/f'asset{i}.json') if (source/f'asset{i}.json').is_file() else None
        kind,record,stock=select_visual(s,source,meta,frames[i]/FPS)
        record['used_stock']=bool(allow_stock and stock); record['scene']=i; record['duration_seconds']=frames[i]/FPS; record['caption_schedule']=caption_schedule(s['line'],durations[i])
        report['visuals'].append(record)
        part=job/f'scene{i}.mp4'
        print(f'Scene {i+1}/{len(scenes)}: {kind}; stock used={record["used_stock"]}',flush=True)
        render_scene({**s,'topic':topic},kind,source/f'voice{i}.wav',stock if allow_stock else None,part,frames[i],i,len(scenes)); parts.append(part)
    assemble(parts,output,report)

def preflight():
    for name in ('ffmpeg','ffprobe'):
        if not shutil.which(name): raise RuntimeError(name+' missing from PATH')
    if 'librsvg' not in run('ffmpeg','-decoders',capture=True).stdout.decode(errors='replace'):
        import playwright.sync_api

def main():
    a=argparse.ArgumentParser(); a.add_argument('--job',required=True); g=a.add_mutually_exclusive_group(required=True);g.add_argument('--offline-from');g.add_argument('--online',action='store_true'); a.add_argument('--topic');a.add_argument('--allow-stock',action='store_true',help='Explicitly accept metadata-only candidate footage; human review still required');v=a.parse_args()
    for n in (v.job,v.offline_from):
        if n and not re.fullmatch('[A-Za-z0-9_-]+',n): a.error('Invalid job name')
    preflight()
    job=ROOT/'state'/'v15'/v.job; output=ROOT/'output'/f'v15-{v.job}.mp4'
    if job.exists() or output.exists() or output.with_suffix('.report.json').exists(): raise FileExistsError('Choose a new job ID')
    if v.offline_from:
        source=ROOT/'state'/'autonomous'/v.offline_from
        if not source.is_dir() or source.is_symlink(): raise ValueError('Original checkpoint is missing or unsafe')
        # All paths in this branch are local. No provider modules are imported.
        produce(source,job,output,v.allow_stock)
    else:
        from vm_v15.online import prepare
        source,voice=prepare(ROOT,v.job,v.topic,v.allow_stock)
        produce(source,job,output,v.allow_stock,voice)
if __name__=='__main__': main()
