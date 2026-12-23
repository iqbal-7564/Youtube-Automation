"""Deterministic SVG generator shared by the browser and FFmpeg render paths."""
import math,html,re,textwrap
from pathlib import Path
from functools import lru_cache
def esc(s): return html.escape(str(s),quote=True)
def circle(x,y,r,fill,stroke='none',sw=1):return f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
def line(x,y,x2,y2,c='#7be5df',w=3):return f'<path d="M{x:.2f} {y:.2f} L{x2:.2f} {y2:.2f}" stroke="{c}" stroke-width="{w}" fill="none" stroke-linecap="round"/>'
def path(d,f='none',s='none',w=1):return f'<path d="{d}" fill="{f}" stroke="{s}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'
def rect(x,y,w,h,f,rx=8,s='none'):return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{f}" stroke="{s}" stroke-width="2"/>'
def text(x,y,s,size=17,fill='#e8f8ff',anchor='middle',weight=700):return f'<text x="{x}" y="{y}" font-family="Arial, DejaVu Sans, sans-serif" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{esc(s)}</text>'
def ring(x,y,r):return circle(x,y,r,'none','#355768',1.4)+circle(x,y,r+18,'none','#274657',1)
def art(k,t,p):
    q=(math.sin(t*3)+1)/2; a=''
    if k=='respiratory':
        a=ring(240,205,150)+path('M223 90 C180 65 116 110 86 200 C48 309 104 332 197 302 Q222 294 222 255 Z','url(#pink)','#f0a6b4',2)+path('M257 90 C300 65 364 110 394 200 C432 309 376 332 283 302 Q258 294 258 255 Z','url(#pink)','#f0a6b4',2)
        a+=path('M240 44 V153 L164 201 M240 153 L316 201','none','#f8cfcc',14)
        for side in (-1,1):
            x=240+76*side
            for j in range(3):
                y=222+j*23;a+=path(f'M{x} 201 Q{x+side*25} {y} {x+side*(45-j*8)} {y+23}','none','#f9d7d6',5)
        for i in range(6):
            f=(p*2+i/6)%1;x=240 if f<.44 else 240+(1 if i%2 else -1)*(f-.44)*170
            a+=circle(x,48+f*205,4,'#88f8ea')
        a+=text(240,27,'Trachea')+text(125,349,'Lung')+text(355,349,'Lung')+text(240,189,'Bronchi',14)
    elif k=='blood':
        a=ring(240,197,158)
        for i in range(7):
            x=70+(i%3)*161+math.sin(t+i)*13;y=81+(i//3)*112+math.cos(t+i)*12
            if i==6:x,y=240,201
            rx,ry=(79,47) if i==6 else (49,29)
            a+=f'<g transform="translate({x} {y}) rotate({i*28+8*math.sin(t)})"><ellipse rx="{rx}" ry="{ry}" fill="url(#red)" stroke="#ffb5b5" stroke-width="2"/><ellipse rx="{rx*.4}" ry="{ry*.28}" fill="#9b3b51" opacity=".6"/></g>'
        a+=text(240,385,'Red blood cells')
    elif k=='virus':
        a=ring(240,194,133)+circle(240,194,91,'#794e87','#f4b2e5',3)+circle(240,194,67,'#44345a','#c28dbd',2)
        for i in range(17):
            ang=i*math.tau/17+t*.13;x=math.cos(ang);y=math.sin(ang)
            a+=line(240+x*91,194+y*91,240+x*117,194+y*117,'#e697cb',5)+circle(240+x*123,194+y*123,7,'#f7b8df')
        a+=path('M211 150 Q270 130 257 172 T216 199 T260 242','none','#fbe4ac',5)+text(240,354,'Virus particle (conceptual)')
    elif k=='heart':
        a=ring(240,194,150)+path('M240 115 C177 43 91 102 113 202 C134 272 214 320 253 339 C301 291 368 233 371 164 C374 91 295 72 240 115 Z','url(#pink)','#f4aebb',3)+path('M240 115 Q207 198 253 339 M135 185 Q191 158 226 191 M254 189 Q316 159 361 177','none','#6d3d57',6)+path('M208 96 V47 H176 M282 101 V31 H333','none','#8acfe6',20)+path('M282 101 V31 H333','none','#e98391',13)+circle(183+q*23,217,9,'#7ae6ef')+circle(297+q*20,217,9,'#ffb9ab')+text(240,372,'Chambers · simplified')
    elif k=='jet':
        a=rect(35,104,410,184,'#335369',55,'#8db3c9')+rect(48,125,382,140,'#102839',43)
        for i in range(9):
            x=103+i*32;h=118-i*5;a+=line(x,196-h/2,x,196+h/2,'#b4ddec' if i<4 else '#f5b27a',7)
        a+=path('M260 166 L328 166 L347 200 L328 233 L260 233 Z','#c96c3b','#ffc38a',2)+rect(52,183,375,28,'url(#metal)',8)
        for i in range(9):
            x=40+((t*95+i*52)%400);a+=circle(x,150+math.sin(x)*12,4,'#ffc874' if x>260 else '#72e9f1')
        a+=text(101,322,'Intake')+text(239,322,'Compressor')+text(384,322,'Exhaust')
    elif k=='orbit':
        a='<ellipse cx="240" cy="197" rx="181" ry="112" fill="none" stroke="#91bcd4" stroke-width="2" stroke-dasharray="5 6"/>'+circle(240,197,46,'url(#sun)')
        angle=t*.85;a+=circle(240+181*math.cos(angle),197+112*math.sin(angle),25,'url(#cyan)','#c0f4ed',2)+text(240,203,'Star',17,'#5e3218')+text(240,351,'Orbit · not to scale')
    elif k=='volcano':
        a=path('M35 316 L178 133 L211 139 L235 112 L272 134 L443 316 Z','#76515b','#ba9290',3)+path('M235 112 L239 205 Q263 248 240 290','none','#ff8e4a',17)+path('M142 290 Q237 248 333 290 Q286 330 142 290 Z','#f56d38','#ffb459',3)
        for i in range(12):
            h=(t*42+i*17)%110;a+=circle(235+math.sin(i*3+h/25)*h*.5,111-h,4+i%4,'#ffd08e')
        a+=text(237,366,'Magma chamber')
    elif k=='plant':
        a=ring(240,194,150)+path('M103 269 Q85 89 385 63 Q399 301 103 269 Z','#3e9c79','#b7f9bc',3)+path('M103 269 L369 80','none','#b7f9bc',5)
        for i in range(5):
            x=133+i*42;y=240-i*30;a+=path(f'M{x} {y} l-19 -57 M{x} {y} l65 8','none','#8adc9e',3)
        a+=circle(72,72,31,'url(#sun)')+text(240,350,'Light + leaf')
    elif k=='quake':
        d=math.sin(t*2.5)*7
        a=rect(42,214+d,192,115,'#8d6a5b',3)+rect(245,214-d,192,115,'#a47c63',3)+path('M42 214 L234 214 L210 330 L42 330 Z','#ad8371','#d7baa1',2)+path('M245 214 L437 214 L437 330 L222 330 Z','#755c6a','#baa5a9',2)+path('M232 214 L213 260 L228 285 L211 330','none','#ffd080',4)+circle(228,267,10,'#ffb466')
        for r in range(24,110,27):a+=circle(228,267,r+q*12,'none','#f9ca83',1.5)
        a+=text(240,178,'Fault movement')
    elif k=='chip':
        a=rect(85,64,310,272,'#254c58',24,'#95cabf')+rect(167,136,146,128,'#112c39',5,'#63d8c7')
        for i in range(5):
            y=122+i*39;a+=path(f'M42 {y} H119 L166 {y+15}','none','#a1bba9',5)+path(f'M438 {y} H360 L314 {y+15}','none','#a1bba9',5)+circle(42+((t*120+i*40)%118),y,4,'#91fbe5')
        a+=text(240,199,'Integrated')+text(240,222,'circuit')+text(240,370,'Signal paths · schematic')
    else:
        a=ring(240,194,120)+ring(240,194,76)
        for i in range(12):
            z=i*math.pi/6;a+=circle(240+146*math.cos(z+t*.11),194+146*math.sin(z+t*.11),3,'#74bfc7')
        a+=circle(240,194,8,'#b5e5e3')
    return a
DEFS="""<defs>
<radialGradient id="bg"><stop stop-color="#185167"/><stop offset=".53" stop-color="#102e42"/><stop offset="1" stop-color="#071522"/></radialGradient>
<linearGradient id="stock" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#071522" stop-opacity=".96"/><stop offset=".40" stop-color="#071522" stop-opacity=".30"/><stop offset=".75" stop-color="#071522" stop-opacity=".95"/></linearGradient>
<linearGradient id="cyan" x2="1" y2="1"><stop stop-color="#b9fff4"/><stop offset="1" stop-color="#2f9eae"/></linearGradient>
<linearGradient id="pink" x2="1" y2="1"><stop stop-color="#f7afb7"/><stop offset="1" stop-color="#98475b"/></linearGradient>
<radialGradient id="red"><stop stop-color="#7d203c"/><stop offset=".5" stop-color="#e96f79"/><stop offset=".9" stop-color="#ff9b9d"/><stop offset="1" stop-color="#ac4558"/></radialGradient>
<linearGradient id="metal" x2="0" y2="1"><stop stop-color="#adc5d5"/><stop offset="1" stop-color="#375a71"/></linearGradient>
<radialGradient id="sun"><stop stop-color="#fff3bb"/><stop offset=".65" stop-color="#ffb658"/><stop offset="1" stop-color="#fc6c35"/></radialGradient>
<pattern id="grid" width="36" height="36" patternUnits="userSpaceOnUse"><path d="M36 0 H0 V36" stroke="#8edcf0" stroke-opacity=".055" fill="none"/></pattern>
</defs>"""
# Conservative text-width approximation; SVG text is kept inside a safe central area.
def wrap(s,n):return textwrap.wrap(s,width=n,break_long_words=True,break_on_hyphens=False)
def frame(s,t,d):
    p=min(1,t/d);idx=next((i for i,w in enumerate(s['timing']) if t<w['end']),len(s['timing'])-1)
    a=f'<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 540 960">{DEFS}'
    a+=rect(0,0,540,960,'url(#stock)' if s['has_stock'] else 'url(#bg)',0)+rect(0,0,540,960,'url(#grid)',0)
    a+=text(36,69,'VISIONARY MINDS',15,'#8be5ee','start')+text(498,69,f"{s['index']+1} / {s['total']}",13,'#a1b9c8','end')
    title=wrap(s['title'],19);size=42 if len(title)<=2 else 34
    for i,x in enumerate(title):a+=text(36,138+i*(size+4),x,size,'#f3f8fc','start',800)
    a+=f'<g transform="translate(30 260)"><g transform="translate(240 200) scale({1+.025*p}) translate(-240 -200)">{art(s["kind"],t,p)}</g></g>'
    if s['kind']=='text':
        for i,x in enumerate(wrap(s['label'],20)):
            a+=text(270,448+i*34,x,27,'#e8f8ff')
    label='Narrated explanation' if s['kind']=='text' else s['label']+' · schematic'
    for i,x in enumerate(wrap(label,36)):a+=text(270,686+i*23,x,17,'#a7d9e6')
    # Each caption chunk has at most four words. Long words are displayed alone.
    start=idx//4*4;group=s['timing'][start:start+4]
    lines=[];current=[];count=0
    for i,w in enumerate(group,start):
        word=w['word']
        if current and count+len(word)+1>20:lines.append(current);current=[];count=0
        current.append((i,word));count+=len(word)+1
    if current:lines.append(current)
    size=min(35,max(20,440/(max(len(' '.join(w for _,w in row)) for row in lines)*.65)))
    for j,row in enumerate(lines):
        a+=f'<text x="260" y="{790+(j-(len(lines)-1)/2)*40}" font-family="Arial, DejaVu Sans, sans-serif" font-size="{size}" font-weight="800" text-anchor="middle" xml:space="preserve">'
        for i,w in row:a+=f'<tspan fill="{"#71e9d6" if i==idx else "#ffffff" if i<idx else "#c9d9e4"}">{esc(w)}{"&#160;" if i!=row[-1][0] else ""}</tspan>'
        a+='</text>'
    a+=rect(36,903,462,4,'#284555',2)+rect(36,903,462*((s['index']+p)/s['total']),4,'#71e9d6',2)
    opacity=max(0,.78*(1-t/.14),.45*(1-(d-t)/.12))
    if opacity:a+=f'<rect width="540" height="960" fill="#071522" opacity="{opacity}"/>'
    return a+'</svg>'
