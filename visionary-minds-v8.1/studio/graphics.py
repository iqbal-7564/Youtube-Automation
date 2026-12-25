"""Original procedural title, process, and quantitative graphics."""
from PIL import Image,ImageDraw,ImageFont
import numpy as np
from functools import lru_cache
from pathlib import Path
import os,math
PALETTES={
 "documentary":("#071522","#234356","#8edbd7"),"talking-head":("#101923","#304755","#7de6de"),
 "explainer":("#0b202a","#254c57","#82e6cf"),"product":("#101512","#304c41","#c5e6ac"),
 "story":("#211326","#623e53","#ffc9a5"),"tutorial":("#101d33","#204c6b","#9ad1ff"),
 "news":("#10172b","#293c62","#eec87a"),"presentation":("#151828","#343f66","#a9caff")}
@lru_cache(maxsize=64)
def font(n,bold=True):
    names=["DejaVuSans-Bold.ttf","arialbd.ttf"] if bold else ["DejaVuSans.ttf","arial.ttf"]
    for root in [os.environ.get("VM_FONT_DIR","/usr/share/fonts/truetype/dejavu"),"C:/Windows/Fonts","/System/Library/Fonts/Supplemental"]:
        for name in names:
            if (Path(root)/name).is_file():return ImageFont.truetype(str(Path(root)/name),max(10,n))
    return ImageFont.truetype(names[0],max(10,n))
def wrap(text,f,maxw):
    lines=[]; curr=""
    for word in text.split():
        # Handle unbroken words without clipping.
        pieces=[]
        while f.getlength(word)>maxw and len(word)>1:
            k=max(1,int(len(word)*maxw/f.getlength(word)))
            while k>1 and f.getlength(word[:k])>maxw:k-=1
            pieces.append(word[:k]);word=word[k:]
        for w in pieces+[word]:
            v=(curr+" "+w).strip()
            if curr and f.getlength(v)>maxw:lines.append(curr);curr=w
            else:curr=v
    if curr:lines.append(curr)
    return lines
def fit(draw,text,xy,maxw,maxh,start,minsize=12,color="white",bold=True,anchor="lt"):
    size=start
    while size>=minsize:
        f=font(size,bold);lines=wrap(text,f,maxw)
        if len(lines)*size*1.26<=maxh:break
        size-=2
    if size<minsize:raise ValueError("Too much text for this visual")
    for i,line in enumerate(lines):draw.text((xy[0],xy[1]+round(i*size*1.26)),line,font=f,fill=color,anchor=anchor)
def render(plan,s,out,w,h):
    from PIL.ImageColor import getrgb
    a,b,c=PALETTES[plan["style"]];aa=np.array(getrgb(a));bb=np.array(getrgb(b))
    x,y=np.meshgrid(np.linspace(0,1,w,dtype=np.float32),np.linspace(0,1,h,dtype=np.float32))
    g=np.exp(-((x-.25)**2*4+(y-.22)**2*3))
    im=Image.fromarray(np.clip(aa[None,None,:]+(bb-aa)[None,None,:]*g[:,:,None],0,255).astype("uint8"))
    d=ImageDraw.Draw(im);m=round(min(w,h)*.085);unit=min(w,h)
    d.line((m,m,w-m,m),fill=c,width=max(2,unit//260))
    fit(d,s["title"],(m,int(h*.11)),w-2*m,int(h*.24),int(unit*.07),color="white")
    top=int(h*.38);bottom=int(h*.78);cols=s["labels"]
    if s["visual"]=="diagram":
        n=len(cols);step=(bottom-top)/n
        for i,label in enumerate(cols):
            y0=top+i*step
            d.rounded_rectangle((m,y0,w-m,y0+step*.71),radius=int(unit*.013),fill="#17323e",outline=c,width=max(2,unit//350))
            fit(d,label,(m+int(unit*.035),int(y0+step*.10)),w-2*m-int(unit*.07),int(step*.58),int(min(unit*.045,step*.30)),color="white")
            if i<n-1:d.line((w//2,y0+step*.71,w//2,y0+step),fill=c,width=max(2,unit//220))
    elif s["visual"]=="chart":
        n=len(cols);step=(bottom-top)/n;maxv=max(s["values"]) or 1
        for i,(label,val) in enumerate(zip(cols,s["values"])):
            y0=top+i*step
            fit(d,label,(m,int(y0)),int(w*.69),int(step*.35),int(min(unit*.032,step*.27)),color="white")
            d.text((w-m,int(y0)),f"{val:g}",font=font(int(min(unit*.032,step*.27))),fill=c,anchor="ra")
            d.rounded_rectangle((m,y0+step*.42,w-m,y0+step*.66),radius=6,fill="#253b46")
            if val:d.rounded_rectangle((m,y0+step*.42,m+(w-2*m)*val/maxv,y0+step*.66),radius=6,fill=c)
    else:
        # A typographic scene, explicitly not simulated reality.
        if s["narration"]:fit(d,s["narration"],(m,top),w-2*m,bottom-top,int(unit*.043),color="#d5e3ea",bold=False)
    im.save(out)
