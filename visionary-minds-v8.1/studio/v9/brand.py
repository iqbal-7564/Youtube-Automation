"""Original broadcast-inspired typography; motion-safe ASS chapter/source and captions."""
import re
from studio.editor import timecode

def safe(s):
    return str(s).replace("\\","").replace("{","").replace("}","").replace("\n","\\N").replace("\r","")

HIGHLIGHT="&H0028E6FF&"

def word_events(tokens,shots,maximum=3):
    """(start,end,words,active_index): small groups, the spoken word highlighted."""
    groups=[]
    for shot in shots:
        timed=[t for t in tokens if t["shot_id"]==shot["id"]];i=0;shown=[]
        for word in shot["narration"].split():
            # Keep authored spelling (3.5, well-known); consume its aligned sub-words.
            n=len(re.findall(r"[\w]+(?:['’][\w]+)?",word))
            if not n or i>=len(timed):continue
            part=timed[i:i+n];i+=n
            shown.append((word,part[0]["start"],part[-1]["end"]))
            if len(shown)==maximum or word[-1] in ".!?,;:":groups.append(shown);shown=[]
        if shown:groups.append(shown)
    out=[]
    for k,g in enumerate(groups):
        limit=groups[k+1][0][1] if k+1<len(groups) else g[-1][2]+.25
        for j,(_,start,end) in enumerate(g):
            stop=g[j+1][1] if j+1<len(g) else min(limit,end+.25)
            if stop-start>=.01:out.append((start,stop,[x[0] for x in g],j))
    return out

def branded_ass(path,captions,rows,w,h,include_brand=True,tokens=None,shots=None):
    fs=round(w*.075)
    header=f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,{fs},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,7,3,2,90,150,{int(h*.23)},1
Style: Brand,DejaVu Sans,{round(w*.022)},&H50FFFFFF,&H00FFFFFF,&H60000000,&H60000000,-1,0,0,0,100,100,2,0,1,2,0,7,60,60,40,1
Style: Source,DejaVu Sans,{round(w*.017)},&H70FFFFFF,&H00FFFFFF,&H70000000,&H70000000,0,0,0,0,100,100,1,0,1,2,0,7,60,60,75,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def event(a,b,sty,s):return f"Dialogue: 0,{timecode(a,True)},{timecode(b,True)},{sty},,0,0,0,,{safe(s)}\n"
    end=rows[-1]["end"];lines=[header]
    if include_brand:lines.append(event(0,end,"Brand","VISIONARY MINDS"))
    for row in rows:
        source=("LICENSED FOOTAGE" if row["visual_intent"]=="licensed real footage" else
                "3D ILLUSTRATION" if "Blender" in (row.get("rights") or "") else
                "EXPLANATORY GRAPHIC" if row["route"] in ("diagram","chart","comparison","timeline","text") else
                "SYNTHETIC ILLUSTRATION" if row["route"] in ("photo","motion","presenter") else "LOCAL ASSET")
        lines.append(event(row["start"],row["end"],"Source",source))
    if tokens and shots:
        for a,b,words,active in word_events(tokens,shots):
            text=" ".join(("{\\c"+HIGHLIGHT+"}"+safe(x).upper()+"{\\r}") if j==active else safe(x).upper() for j,x in enumerate(words))
            pop="{\\fscx86\\fscy86\\t(0,90,\\fscx100\\fscy100)}" if active==0 else ""
            # Graphic layouts have labels down to ~80% height: place captions below them.
            graphic=any(r["start"]<=a<r["end"] and r["route"] in ("diagram","chart","comparison","timeline","text") for r in rows)
            margin=int(h*.12) if graphic else 0
            lines.append(f"Dialogue: 1,{timecode(a,True)},{timecode(b,True)},Caption,,0,0,{margin},,{pop}{text}\n")
    else:lines.extend(event(a,b,"Caption",s) for a,b,s in captions)
    path.write_text("".join(lines),encoding="utf-8")
