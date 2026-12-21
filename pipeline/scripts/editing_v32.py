"""V3.2 local editorial styles and speech-timed ASS captions."""
import re
from pathlib import Path
STYLES = {"SPACE": ("space cinematic", "&H0055DFFF"), "OCEAN": ("ocean mystery", "&H00FFE080"), "SCIENCE": ("science explainer", "&H0080FFBD"), "NATURE": ("nature documentary", "&H0080E8FF"), "ANIMALS": ("wildlife documentary", "&H0080E8FF"), "HUMAN": ("human science", "&H00E8A8FF"), "COMPARISON": ("visual comparison", "&H00FFFFFF")}
def style_for(intent):
    return STYLES.get(intent.upper(), STYLES["SCIENCE"])
def plan(timeline, intent):
    timeline["editing_style"], timeline["caption_accent"] = style_for(intent)
    for i, sc in enumerate(timeline["scenes"]):
        sc["transition"] = "cut"
        sc["motion_emotion"] = ("neutral" if intent.upper() in ("NATURE", "ANIMALS") else "mysterious") if i == 0 else ("neutral" if i % 2 else "excited")
    return timeline

def stamp(ms):
    cs = max(0, int(ms)) // 10
    return f"{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}"
def safe(text):
    return re.sub(r"[{}\\\r\n]", "", text)
def captions(timeline, out_dir):
    accent = timeline.get("caption_accent", STYLES["SCIENCE"][1])
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,66,&H00FFFFFF,&H00FFFFFF,&H00101820,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,5,90,160,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events=[]
    for sc in timeline["scenes"]:
        words=sc.get("word_boundaries", [])
        if not words: raise RuntimeError("V3.2 requires actual word boundary timing")
        limit=sc["duration_ms"]-sc.get("_voice_pad_ms",300)
        prev=-1
        for w in words:
            if not 0 <= w["start"] < w["end"] <= limit+100 or w["start"] < prev: raise RuntimeError("Invalid word boundaries")
            prev=w["start"]
        for i in range(0,len(words),2):
            group=words[i:i+2]
            for j,w in enumerate(group):
                start=w["start"]; end=group[j+1]["start"] if j+1<len(group) else w["end"]
                end=min(end,limit,words[i+j+1]["start"] if i+j+1<len(words) else limit)
                if end-start<10: continue
                text=" ".join((r"{\c"+accent+r"&\fscx106\fscy106}" if k==j else r"{\c&H00FFFFFF&\fscx100\fscy100}")+safe(x["text"]) for k,x in enumerate(group))
                events.append(f"Dialogue: 0,{stamp(sc['start_ms']+start)},{stamp(sc['start_ms']+end)},Default,,0,0,0,,"+r"{\an5\pos(500,1250)}"+text)
    if not events: raise RuntimeError("No timed captions")
    out_dir.mkdir(parents=True,exist_ok=True)
    p=out_dir/"full_video.ass";p.write_text(header+"\n".join(events),encoding="utf-8");return p
