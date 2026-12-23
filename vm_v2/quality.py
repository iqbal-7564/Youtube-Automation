"""V2 review-only enhancements. No publishing or paid API fallback."""
import re, math, wave, struct, os
from pathlib import Path
from vm_v15 import engine as e, graphics as g


def kind(scene):
    s=scene['title']+' '+scene['line']
    if re.search(r'photosynth|chlorophyll|chloroplast|carbon dioxide|carbon cycle|carbonat',s,re.I):
        if re.search(r'carbonat|limestone|shell',s,re.I): return 'carbonate'
        if re.search(r'photosynth|chlorophyll|chloroplast|sunlight|leaf|leaves',s,re.I): return 'photosynthesis'
        return 'carbon'
    return e.diagram(s)


def art(k,t,p):
    if k=='photosynthesis':
        a=g.path('M160 260 Q95 75 365 105 Q400 295 160 260 Z','#287c53','#a6e9ad',4)+g.line(160,260,355,112,'#b2e9a4',4)
        a+=g.circle(240,35,25,'#ffd16c')+g.text(240,78,'Sunlight',16)
        a+=g.path('M240 82 V115 l-8 -12 m8 12 l8 -12','none','#ffd16c',4)
        a+=g.text(70,145,'CO₂',24)+g.path('M95 155 H155 l-12 -8 m12 8 l-12 8','none','#b3e8ff',4)
        a+=g.text(415,145,'O₂',24)+g.path('M345 155 H390 l-12 -8 m12 8 l-12 8','none','#b3e8ff',4)
        a+=g.circle(95+60*((t*.8)%1),155,5,'#b3e8ff')+g.circle(345+45*((t*.8)%1),155,5,'#b3e8ff')
        a+=g.text(240,320,'Water + CO₂ → sugars + O₂',19)+g.text(240,350,'Simplified photosynthesis',15)
        return a
    if k=='carbon':
        a=g.rect(145,30,190,65,'#284e68',14)+g.text(240,69,'Atmospheric CO₂',19)
        a+=g.rect(20,220,195,75,'#235e48',12)+g.text(117,263,'Plants',21)+g.rect(265,220,195,75,'#23566b',12)+g.text(362,263,'Ocean',21)
        for x in (117,362):
            a+=g.path(f'M240 100 L{x} 210 l-3 -15 m3 15 l15 -3','none','#90e5d6',3)
            f=(t*.45)%1;a+=g.circle(240+(x-240)*f,100+110*f,6,'#d8fff0')
        return a+g.text(240,350,'Carbon moves between reservoirs',17)
    if k=='carbonate':
        return g.rect(30,45,420,260,'#194d65',12)+g.text(240,90,'Dissolved carbon',20)+g.path('M240 105 V175 l-10 -12 m10 12 l10 -12','none','#a9e8e4',4)+g.path('M135 270 Q130 125 240 185 Q350 125 345 270 Z','#d7b68b','#fff0ce',3)+g.text(240,245,'CaCO₃',26)+g.text(240,345,'Carbonate shells · schematic',17)
    if k=='text': return ''
    return ORIGINAL_ART(k,t,p)

ORIGINAL_ART=g.art
ORIGINAL_FRAME=g.frame

def frame(s,t,d):
    # Keep background visible; no generic orbit/particle decoration.
    svg=ORIGINAL_FRAME(s,t,d)
    return svg.replace('stop-opacity=".96"','stop-opacity=".82"').replace('stop-opacity=".95"','stop-opacity=".78"').replace('stop-opacity=".30"','stop-opacity=".12"')


def speech(text,path):
    from kokoro import KPipeline
    import numpy as np
    if not hasattr(speech,'pipeline'): speech.pipeline=KPipeline(lang_code='a',repo_id='hexgrad/Kokoro-82M')
    text=re.sub(r'\bCO₂\b','carbon dioxide',text).replace('CO2','carbon dioxide').replace('O₂','oxygen').replace('CaCO₃','calcium carbonate')
    chunks=[np.asarray(audio,dtype=np.float32) for _,_,audio in speech.pipeline(text,voice='af_heart',speed=1.0)]
    if not chunks: raise RuntimeError('Natural narration unavailable')
    audio=np.concatenate(chunks)
    if not np.isfinite(audio).all() or np.max(np.abs(audio))<.01: raise RuntimeError('Invalid narration')
    with wave.open(str(path),'wb') as w:
        w.setparams((1,2,24000,0,'NONE',''));w.writeframes((np.clip(audio,-1,1)*32767).astype('<i2').tobytes())
    return 'Kokoro af_heart local CPU'


def bed(path,seconds,cuts=()):
    # Silence rather than monotonous drone; subtle short original transition accents.
    rate=24000
    with wave.open(str(path),'wb') as w:
        w.setparams((1,2,rate,0,'NONE',''))
        data=bytearray()
        for i in range(round(seconds*rate)):
            t=i/rate; v=0
            for cut in cuts:
                x=t-cut
                if 0<=x<.12: v+=180*math.sin(2*math.pi*(360*x+600*x*x))*math.sin(math.pi*x/.12)**2
            data.extend(struct.pack('<h',round(v)))
        w.writeframes(data)
