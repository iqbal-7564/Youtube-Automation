"""Synthetic offline smoke test: verifies actual moving background compositing, not editorial quality."""
from pathlib import Path
from .engine import ROOT, produce, read, save, run, wav_length
from .online import speech
import argparse, math

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--job',required=True)
    a=p.parse_args()
    import re
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',a.job):p.error('Invalid job')
    src=ROOT/'state'/'cloud-smoke'/a.job
    src.mkdir(parents=True,exist_ok=False)
    lines=[
        ('Airway pathway','Air travels down the trachea and branches through the bronchi into both lungs.','Trachea and bronchi','lungs trachea bronchi'),
        ('Red blood cells','Red blood cells contain hemoglobin, which helps carry oxygen from lungs to body tissues.','Oxygen transport','red blood cells'),
        ('Respiratory viruses','Some respiratory viruses infect cells lining the airways, and inflammation can affect breathing.','Virus particle','respiratory virus infection')]
    ev=[]; scenes=[]
    for i,(title,line,label,query) in enumerate(lines):
        ev.append({'id':str(i),'title':'Synthetic smoke-test evidence','url':'https://example.invalid/smoke-'+str(i),'excerpt':line})
        scenes.append({'title':title,'line':line,'label':label,'query':query,'source_id':str(i),'quote':line})
        speech(line,src/f'voice{i}.wav')
    save(src/'topic.json','Respiratory system (synthetic cloud smoke test)')
    save(src/'plan.json',{'scenes':scenes});save(src/'evidence.json',ev)
    duration=math.ceil(wav_length(src/'voice0.wav')*30)/30+.3
    run('ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=540x960:rate=30','-t',str(duration),'-an','-c:v','libx264','-preset','fast','-threads','2','-pix_fmt','yuv420p',src/'synthetic-motion.mp4')
    save(src/'asset0.json',{'provider':'synthetic test pattern (not real stock)','page':'https://example.invalid/smoke','file':'synthetic-motion.mp4','tags':'lungs trachea bronchi'})
    save(src/'asset2.json',{'provider':'synthetic rejected metadata','page':'https://example.invalid/coastal-ocean-view','query':'respiratory virus infection','file':'synthetic-motion.mp4'})
    output=ROOT/'output'/f'v15-{a.job}.mp4'
    produce(src,ROOT/'state'/'v15'/a.job,output,allow_stock=True,voice_provider='local smoke-test TTS')
    report=read(output.with_suffix('.report.json'))
    assert report['technical_pass'] and report['visuals'][0]['used_stock'] and not report['visuals'][2]['used_stock'], 'Hybrid smoke validation failed'
    report['synthetic_smoke_test']=True
    save(output.with_suffix('.report.json'),report)
    print('HYBRID SMOKE PASS: moving background accepted and unrelated metadata rejected.')
if __name__=='__main__':main()
