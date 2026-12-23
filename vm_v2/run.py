import argparse, os, re, math
from vm_v15 import engine as e, graphics as g
from . import online as o
from . import quality as q

def main():
    p=argparse.ArgumentParser();p.add_argument('--job',required=True);p.add_argument('--topic',default='How photosynthesis moves carbon through Earth');a=p.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]+',a.job):p.error('Invalid job')
    os.environ['VM_PUBLISH']='0'
    e.preflight()
    o.speech=q.speech;g.art=q.art;g.frame=q.frame;e.make_bed=q.bed
    old=e.select_visual
    def select(s,folder,meta,duration):
        _,record,stock=old(s,folder,meta,duration);k=q.kind(s);record['diagram']=k;return k,record,stock
    e.select_visual=select
    source,voice=o.prepare(e.ROOT,a.job,a.topic,True)
    scenes=e.read(source/'plan.json')['scenes']
    accepted=0
    for i,s in enumerate(scenes):
        m=source/f'asset{i}.json';d=math.ceil(e.wav_length(source/f'voice{i}.wav')*30)/30
        _,r,stock=select(s,source,e.read(m) if m.exists() else None,d)
        print('Visual preflight',i+1,r,flush=True);accepted+=bool(stock)
    if not accepted: raise RuntimeError('No relevant stock accepted; review before rendering')
    output=e.ROOT/'output'/f'v2-{a.job}.mp4'
    e.produce(source,e.ROOT/'state'/'v2'/a.job,output,True,voice)
    report=e.read(output.with_suffix('.report.json'));report.update(version='2.0-preview',sound='speech-first, no drone; original transition accents',publish=False);e.save(output.with_suffix('.report.json'),report)
if __name__=='__main__':main()
