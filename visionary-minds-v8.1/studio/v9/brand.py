"""Original broadcast-inspired typography; motion-safe ASS chapter/source and captions."""
from studio.editor import timecode

def safe(s):
    return str(s).replace("\\","").replace("{","").replace("}","").replace("\n","\\N").replace("\r","")

def branded_ass(path,captions,rows,w,h,include_brand=True):
    fs=round(w*.054)
    header=f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,{fs},&H00FFFFFF,&H00FFFFFF,&H00130E0A,&H00130E0A,-1,0,0,0,100,100,0,0,3,9,0,2,72,145,{int(h*.155)},1
Style: Brand,DejaVu Sans,{round(w*.027)},&H00FFFFFF,&H00FFFFFF,&H00130E0A,&H00130E0A,-1,0,0,0,100,100,2,0,3,9,0,7,60,60,40,1
Style: Source,DejaVu Sans,{round(w*.021)},&H00E6D9C4,&H00FFFFFF,&H00130E0A,&H00130E0A,-1,0,0,0,100,100,1,0,3,7,0,7,60,60,100,1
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
    lines.extend(event(a,b,"Caption",s) for a,b,s in captions)
    path.write_text("".join(lines),encoding="utf-8")
