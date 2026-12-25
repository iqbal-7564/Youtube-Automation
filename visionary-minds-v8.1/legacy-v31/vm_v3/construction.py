"""Validated, declarative procedural scene language; never executes AI-supplied code."""
from __future__ import annotations
import math
PALETTE={"cyan":(79,231,221),"gold":(255,182,92),"blue":(80,139,197),"red":(239,107,92),"green":(96,188,137),"white":(218,237,244),"slate":(113,140,160)}
KINDS={"box","sphere","arrow","path","label","particle","wave"}
def n(v,lo=0,hi=1000):
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError("Invalid geometry coordinate")
    return v
def point(v):
    if not isinstance(v,list) or len(v)!=2:raise ValueError("Expected coordinate pair")
    return tuple(n(z,25,975) for z in v)
def validate_spec(spec):
    if not isinstance(spec,list) or not 3<=len(spec)<=18:raise ValueError("Need 3–18 visual primitives")
    kinds=set();labels=0;animated=0
    for item in spec:
        if not isinstance(item,dict) or item.get("kind") not in KINDS or item.get("color") not in PALETTE:raise ValueError("Unsupported primitive")
        k=item["kind"];kinds.add(k)
        allowed={"kind","color"}
        if k in {"box","sphere","particle","label","arrow","wave"}:
            point(item.get("at"));allowed.add("at")
        if k=="box":
            end=point(item.get("to"));allowed.add("to")
            a=point(item["at"])
            if end[0]-a[0]<60 or end[1]-a[1]<40:raise ValueError("Box too small or reversed")
        if k in {"sphere","particle"}:
            radius=n(item.get("radius"),8,150 if k=="sphere" else 32);allowed.add("radius")
            x,y=point(item["at"])
            if not radius+12<=x<=988-radius or not radius+12<=y<=988-radius:raise ValueError("Sphere exceeds safe canvas")
        if k=="label":
            t=item.get("text");allowed.add("text")
            if not isinstance(t,str) or not 1<=len(t)<=25 or "\n" in t:raise ValueError("Bad label")
            x,y=point(item["at"])
            if not 180<=x<=820 or not 40<=y<=960:raise ValueError("Label outside safe center")
            labels+=1
        if k in {"arrow","particle","wave"}:
            point(item.get("to"));allowed.add("to");animated+=1
            if k=="wave" and item["to"][0]-item["at"][0]<90:raise ValueError("Wave must go left to right")
        if k=="path":
            pts=item.get("points");allowed.add("points")
            if not isinstance(pts,list) or not 2<=len(pts)<=12:raise ValueError("Bad path")
            for x in pts:point(x)
        if set(item)!=allowed:raise ValueError("Unknown fields or wrong primitive schema")
    if labels<1 or animated<1 or not kinds&{"box","sphere","wave","path"}:raise ValueError("Need meaningful objects, labels and movement; no decorative fallback")
    return spec
def draw_construction(c,spec,t,p):
    from .visuals import panel,paste_sphere,smooth,lerp
    panel(c,42,250,636,660)
    def P(pt):return (57+606*pt[0]/1000,270+615*pt[1]/1000)
    for item in spec:
        k=item["kind"];color=PALETTE[item["color"]]
        if k=="box":
            a=P(item["at"]);b=P(item["to"]);depth=14; shade=tuple(int(q*.50) for q in color);light=tuple(min(255,int(q*1.12)) for q in color)
            c.poly([a,(b[0],a[1]),b,(a[0],b[1])],color)
            c.poly([a,(a[0]+depth,a[1]-depth),(b[0]+depth,a[1]-depth),(b[0],a[1])],light)
            c.poly([(b[0],a[1]),(b[0]+depth,a[1]-depth),(b[0]+depth,b[1]-depth),b],shade)
        elif k=="sphere":paste_sphere(c,P(item["at"]),max(5,round(item["radius"]*.60)),color,7)
        elif k=="label":c.text(*P(item["at"]),item["text"],16,color,True,"mm",1)
        elif k=="path":c.line([P(x) for x in item["points"]],color,4)
        elif k=="arrow":
            a=P(item["at"]);b=P(item["to"]);q=.12+.88*smooth(min(1,p*1.7));c.arrow(a,(lerp(a[0],b[0],q),lerp(a[1],b[1],q)),color,4)
        elif k=="particle":
            a=P(item["at"]);b=P(item["to"]);q=smooth(p);c.glow(lerp(a[0],b[0],q),lerp(a[1],b[1],q),max(4,item["radius"]*.6),color)
        elif k=="wave":
            a=P(item["at"]);b=P(item["to"]);pts=[]
            for i in range(101):
                q=i/100;pts.append((lerp(a[0],b[0],q),lerp(a[1],b[1],q)+20*math.sin(16*q-5*t)))
            c.line(pts,color,4)
