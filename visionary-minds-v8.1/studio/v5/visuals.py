"""Original animated editorial graphics. Drawn from validated scene data, not generated facts."""
from __future__ import annotations
import subprocess,math
from PIL import Image,ImageDraw
from studio.graphics import font,wrap,PALETTES
from studio.core import FPS,offline_env

def label(d,text,box,start,color,bold=True,align="left"):
    x,y,x1,y1=box; mw=x1-x; mh=y1-y
    for size in range(max(10,int(start)),9,-1):
        f=font(size,bold);lines=wrap(text,f,mw);step=math.ceil(size*1.25)
        if len(lines)*step<=mh:break
    else:raise ValueError("Graphic label exceeds available space")
    top=y+(mh-len(lines)*step)/2
    for i,line in enumerate(lines):
        xx=x if align=="left" else (x+x1)/2
        d.text((xx,top+i*step),line,font=f,fill=color,anchor="lt" if align=="left" else "mt")

def frame(plan,s,w,h,progress):
    bg,secondary,accent=PALETTES[plan["style"]]; ink="#f3f5f1"; mute="#a3b8c2"
    im=Image.new("RGB",(w,h),bg);d=ImageDraw.Draw(im)
    u=min(w,h);m=round(u*.08);p=round(u*.038);radius=max(5,round(u*.024));stroke=max(2,round(u*.004))
    top=int(h*.23);bottom=int(h*.77)
    route=s["route"];cols=s["labels"];n=len(cols);lower=[x.lower() for x in cols]
    optical=route=="diagram" and len(cols)==2 and "lens" in lower[0] and "sensor" in lower[1] and "light" in s["narration"].lower()
    aperture=route=="comparison" and len(cols)==2 and "aperture" in lower[0] and "aperture" in lower[1] and {"wide","narrow"} <= set(s["narration"].lower().split())
    signal=route=="diagram" and len(cols)==2 and "light" in lower[0] and "signal" in lower[1] and "sensor" in s["narration"].lower() and "camera" in (plan["title"]+" "+s["narration"]).lower()
    heading="Light path" if optical else ("Aperture comparison" if aperture else ("Sensor conversion" if signal else s["title"]))
    # A single necessary heading; captions reserved for lower safe area.
    label(d,heading,(m,int(h*.055),w-m,int(h*.19)),u*.071,ink)
    d.line((m,int(h*.20),m+round(u*.15),int(h*.20)),fill=accent,width=stroke)
    # Progressive focus finishes before the scene ends. All text remains readable.
    phase=min(1,progress/.72)
    shown=max(1,min(n,math.ceil(phase*n)))
    # Topic-specific opt-in educational schematic: only when explicit scene content
    # describes the lens -> sensor sequence. It is qualitative, not an optical simulation.
    if optical:
        x0=m; x1=int(w*.36); x2=int(w*.80); yc=int(h*.46)
        rh=min(int(h*.17),int(u*.15)); sensor_width=max(7,int(u*.023))
        # Real optical idea: incoming parallel rays bend through a convex lens to a sensor plane.
        d.line((x0,yc,w-m,yc),fill="#536572",width=1)
        lens=(x1-u*.055,yc-rh,x1+u*.055,yc+rh)
        d.ellipse(lens,fill="#244955",outline=accent,width=stroke*2)
        d.rounded_rectangle((x2,yc-rh,x2+sensor_width,yc+rh),radius=4,fill="#2e6371",outline=accent,width=stroke)
        for offset in (-.65,-.32,0,.32,.65):
            y=yc+rh*offset
            d.line((x0,y,x1,y),fill="#f0d48f",width=stroke)
            ex=x1+(x2-x1)*phase;ey=y+(yc-y)*phase
            d.line((x1,y,ex,ey),fill="#f0d48f",width=stroke)
        label(d,"Lens",(m,int(h*.63),int(w*.57),int(h*.70)),u*.042,ink,align="center")
        label(d,"Image sensor",(int(w*.58),int(h*.63),w-m,int(h*.70)),u*.042,ink,align="center")
    elif signal:
        # Qualitative sensor/pixel array: light arrives; an electrical signal is output.
        cy=int(h*.43);sx=int(w*.43);ex=int(w*.64);rh=min(int(h*.15),round(u*.14))
        d.rounded_rectangle((sx,cy-rh,ex,cy+rh),radius=radius,fill=secondary,outline=accent,width=stroke)
        for a in range(4):
            for b in range(4):
                px=sx+(ex-sx)*(a+.5)/4;py=cy-rh+(2*rh)*(b+.5)/4;r=max(2,round(u*.009))
                d.rectangle((px-r,py-r,px+r,py+r),fill=("#e3c87f" if a<math.ceil(phase*4) else mute))
        for i in (-1,0,1):
            y=cy+rh*i*.6
            d.line((m,y,sx-stroke*2,y),fill="#f0d48f",width=stroke)
            d.polygon([(sx-stroke*2,y),(sx-stroke*7,y-stroke*3),(sx-stroke*7,y+stroke*3)],fill="#f0d48f")
        waveform=[]
        for i in range(0,round((w-m-ex-stroke*2)*phase)+1,2):
            waveform.append((ex+stroke*2+i,cy+rh*.30*math.sin(i/max(1,u)*math.pi*24)))
        if len(waveform)>1:d.line(waveform,fill=accent,width=stroke*2)
        label(d,"Light",(m,int(h*.61),sx,int(h*.72)),u*.044,ink,align="center")
        label(d,"Sensor",(sx,int(h*.61),ex,int(h*.72)),u*.037,ink,align="center")
        label(d,"Electrical signal",(ex,int(h*.61),w-m,int(h*.72)),u*.035,ink,align="center")
    elif route=="diagram" or route=="timeline":
        horizontal=w>h*1.18 and n<=3
        if horizontal:
            gap=round(u*.055);cw=(w-2*m-(n-1)*gap)/n
            for i,t in enumerate(cols):
                x=m+i*(cw+gap);y=top+int((bottom-top)*.12)
                fill=secondary if i<shown else "#15252f"
                d.rounded_rectangle((x,y,x+cw,bottom),radius=radius,fill=fill,outline=accent if i<shown else "#3e515b",width=stroke)
                label(d,t,(x+p,y+p,x+cw-p,bottom-p),u*.046,ink if i<shown else mute,align="center")
                if i<n-1:
                    yy=(y+bottom)/2; ax=x+cw+gap*.8;clr=accent if i+1<shown else mute
                    d.line((x+cw+stroke,yy,ax,yy),fill=clr,width=stroke)
                    d.polygon([(ax,yy),(ax-gap*.21,yy-gap*.13),(ax-gap*.21,yy+gap*.13)],fill=clr)
        else:
            gap=max(5,min(round(u*.054),round((bottom-top)/(n*3))));rh=(bottom-top-(n-1)*gap)/n
            for i,t in enumerate(cols):
                y=top+i*(rh+gap);x=m+round(u*.12)
                dot=m+round(u*.042);yy=y+rh/2;clr=accent if i<shown else mute
                if i<n-1:d.line((dot,yy,dot,yy+rh+gap),fill=accent if i+1<shown else "#3e515b",width=stroke)
                r=max(4,round(u*.012));d.ellipse((dot-r,yy-r,dot+r,yy+r),fill=clr)
                d.rounded_rectangle((x,y,w-m,y+rh),radius=radius,fill=secondary if i<shown else "#15252f",outline=clr,width=stroke)
                label(d,t,(x+p,y+2,w-m-p,y+rh-2),min(u*.044,rh*.43),ink if i<shown else mute)
    elif route=="comparison":
        gap=round(u*.035)
        if w>=h*.95:
            cw=(w-2*m-gap)/2;boxes=[(m,top,m+cw,bottom),(m+cw+gap,top,w-m,bottom)]
        else:
            rh=(bottom-top-gap)/2;boxes=[(m,top,w-m,top+rh),(m,top+rh+gap,w-m,bottom)]
        for i,(t,b) in enumerate(zip(cols,boxes)):
            x,y,x1,y1=b;clr=accent if i<shown else mute
            d.rounded_rectangle(b,radius=radius,fill=secondary if i<shown else "#15252f",outline=clr,width=stroke)
            d.line((x+p,y+p,x+p+u*.09,y+p),fill=clr,width=stroke*2)
            if aperture:
                # Qualitative aperture iris illustration, no fabricated quantitative values.
                cx=(x+x1)/2; cy=y+(y1-y)*.38
                rr=min((x1-x)*.32,(y1-y)*.25);hole=rr*(.58 if "wide" in t.lower() else .22)
                d.ellipse((cx-rr,cy-rr,cx+rr,cy+rr),fill="#0b141b",outline=clr,width=stroke)
                for j in range(6):
                    a=j*math.pi/3
                    pts=[(cx+math.cos(a+k)*r,cy+math.sin(a+k)*r) for k,r in [(0,rr),(.96,rr),(.69,hole),(-.28,hole)]]
                    d.polygon(pts,fill=("#49656d" if j%2 else "#617c80"),outline="#0d1b21")
                d.ellipse((cx-hole,cy-hole,cx+hole,cy+hole),fill="#f5df99" if i<shown else "#ad9e74")
                label(d,t,(x+p,y+(y1-y)*.67,x1-p,y1-p),u*.039,ink if i<shown else mute,align="center")
            else:
                label(d,t,(x+p,y+p*2,x1-p,y1-p),u*.051,ink if i<shown else mute,align="center")
    elif route=="chart":
        rh=(bottom-top)/n;maxv=max(s["values"]) or 1
        for i,(t,v) in enumerate(zip(cols,s["values"])):
            y=top+i*rh;fsize=min(u*.038,rh*.30)
            label(d,t,(m,y,w-m-u*.23,y+rh*.43),fsize,ink)
            label(d,f"{v:g}",(w-m-u*.21,y,w-m,y+rh*.43),fsize,accent,align="center")
            y0=y+rh*.53;y1=y+rh*.77
            d.rounded_rectangle((m,y0,w-m,y1),radius=max(3,int((y1-y0)/2)),fill=secondary)
            extent=(w-2*m)*v/maxv*phase
            if extent>0:d.rounded_rectangle((m,y0,m+extent,y1),radius=max(1,min(int((y1-y0)/2),int(extent/2))),fill=accent)
    elif route=="text":
        text=s["narration"]
        import re
        text=re.sub(r"^(?:remember|key takeaway|in short|to summarize|bottom line|in summary)\s*[:,.-]?\s*","",text,flags=re.I) or text
        # The animated line supports emphasis while the content remains fully legible.
        label(d,text,(m,top,w-m,bottom),u*.068,ink)
        d.line((m,bottom,m+(w-2*m)*phase,bottom),fill=accent,width=stroke*2)
    else:raise ValueError("Unsupported graphic")
    return im

def animate(plan,s,source,output,w,h,frames):
    """30 fps output; keyframe graphics updated at 10 fps. Exact frame count."""
    frame(plan,s,w,h,1).save(source)
    args=["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{w}x{h}","-r",str(FPS),"-i","pipe:0","-an","-frames:v",str(frames),"-vf","setsar=1","-c:v","libx264","-preset","veryfast","-crf","20","-threads","3","-pix_fmt","yuv420p",str(output)]
    with subprocess.Popen(args,stdin=subprocess.PIPE,stderr=subprocess.PIPE,env=offline_env()) as proc:
        try:
            data=None
            for i in range(frames):
                if i%3==0 or data is None:data=frame(plan,s,w,h,i/max(1,frames-1)).tobytes()
                proc.stdin.write(data)
            proc.stdin.close()
            err=proc.stderr.read()
            if proc.wait()!=0:raise RuntimeError(f"Animated graphic encode failed: {err.decode(errors='replace')}")
        except BaseException:
            proc.kill();proc.wait();raise
