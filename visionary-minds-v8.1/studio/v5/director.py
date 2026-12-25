"""Local, deterministic editorial routing. All graphic content comes from the script.
No topic discovery, network, or arbitrary fabricated data.
"""
from __future__ import annotations
import re

def compact(s, limit=55):
    s=re.sub(r"\s+", " ",s.strip(" \t.,;:!?"))
    if len(s)<=limit:return s
    return s[:limit-1].rsplit(" ",1)[0].rstrip()+ "…"

def words(s):
    return set(re.findall(r"[a-z0-9]+",s.lower()))

def direct(title, line, style):
    """Return route, visual intent, explanation, exact labels, values and camera.
    Every rule is based on semantic language cues, not the shot number.
    """
    lo=line.lower()
    # Only explicit labeled numbers qualify for a chart. No inferred or invented values.
    pairs=re.findall(r"(?:^|[,;:]\s*|\band\s+)([A-Za-z][A-Za-z0-9 _-]{0,36}?)\s*=\s*(\d+(?:\.\d+)?)(?=\s*(?:[,;.!?]|$|\band\b))",line,re.I)
    if 2<=len(pairs)<=6 and all(float(v)<=1e12 for _,v in pairs):
        return dict(route="chart",visual_intent="quantitative comparison",rationale="Explicit label=value pairs in the narration; bars use only these supplied values.",labels=[compact(k) for k,_ in pairs],values=[float(v) for _,v in pairs],camera="animated bar chart",title="Numerical comparison")
    # Natural spoken quantitative reporting: explicit numbers, labels, common units.
    # Chart only if at least two values use the same authored unit, and the line
    # explicitly reports measurements. No inference from unrelated numbers.
    if re.search(r"\b(?:results|measured|recorded|registered|reported|counted|scored|percent|percentage)\b",lo):
        measured=re.findall(r"(?:^|[,;:]\s*|\band\s+)([A-Za-z][A-Za-z0-9 _-]{0,36}?)\s+(?:measured|recorded|registered|reported|counted|scored)\s+(\d+(?:\.\d+)?)\s*(percent|%|units|points|items|seconds|minutes|grams|kilograms|meters|metres)?(?=\s*(?:[,;.!?]|$|\band\b))",line,re.I)
        units={("%" if u.lower() in ("percent","%") else u.lower()) for _,_,u in measured}
        if 2<=len(measured)<=6 and len(units)==1 and all(float(v)<=1e12 for _,v,_ in measured):
            unit=next(iter(units));title_text="Measured values"+(f" ({unit})" if unit else "")
            return dict(route="chart",visual_intent="quantitative comparison",rationale="Explicit labeled measurements and matching units from narration.",labels=[compact(k) for k,_,_ in measured],values=[float(v) for _,v,_ in measured],camera="animated bar chart",title=title_text)
    # Multiple dated events in ascending chronology.
    dates=re.findall(r"\b(?:in\s+)?((?:18|19|20)\d{2})\b\s*[:,−–-]?\s*([^;,.]+)",line,re.I)
    if 2<=len(dates)<=6 and all(int(a[0])<int(b[0]) for a,b in zip(dates,dates[1:])):
        return dict(route="timeline",visual_intent="chronology",rationale="The script explicitly supplies multiple chronological years and events.",labels=[compact(y+" · "+re.sub(r"\s+and\s*$","",x)) for y,x in dates],values=[],camera="animated timeline",title="Timeline")
    # Sequential wording: show the actual clauses, rather than invented process steps.
    seq=re.split(r"\s*[,;]?\s*\b(?:first|next|then|finally|afterward|afterwards)\b\s*[:,]?\s*",line,flags=re.I)
    seq=[compact(x) for x in seq if x.strip(" .,:;")]
    if 2<=len(seq)<=6 and re.search(r"\b(?:then|next|finally|afterwards?)\b",lo):
        return dict(route="diagram",visual_intent="process / sequence",rationale="Sequential phrases identify a process; stages are extracted from the narration.",labels=seq,values=[],camera="progressive process graphic",title="How it works")
    # A conversion or transformation is a mechanism, not a photograph of an
    # invisible event. Display only the explicitly named input and output.
    conversion=re.search(r"\b(?:converts?|transforms?|turns?)\s+(.{1,55}?)\s+into\s+(.{1,55}?)[.!?]?$",line,re.I)
    if conversion:
        return dict(route="diagram",visual_intent="input-to-output mechanism",rationale="The sentence explicitly names an input and its transformed output; use an explanatory flow diagram.",labels=[compact(conversion.group(1)),compact(conversion.group(2))],values=[],camera="animated transformation diagram",title="Conversion")
    # Explicit side-by-side contrast. Each half is a phrase from the script.
    split=re.split(r"\s*[,;]?\s*\b(?:versus|vs\.?|whereas|in contrast to|compared (?:with|to)|rather than)\b\s*",line,maxsplit=1,flags=re.I)
    if len(split)==2 and all(s.strip(" .,:;") for s in split):
        return dict(route="comparison",visual_intent="side-by-side comparison",rationale="The narration explicitly contrasts two alternatives.",labels=[compact(s) for s in split],values=[],camera="side-by-side cards with staged reveal",title="Compare")
    if re.search(r"\b(?:remember|key takeaway|in short|to summarize|bottom line|the main point|in summary)\b",lo):
        return dict(route="text",visual_intent="takeaway emphasis",rationale="Summary or takeaway language calls for concise typography.",labels=[],values=[],camera="kinetic text reveal",title="Takeaway")
    # Contextual photographic treatment: scene words outrank title words.
    scene=words(line);topic=words(title)
    categories=[
      ({"microscope","sensor","chip","circuit","lens","semiconductor","texture","cell","aperture","component","transistor","molecule","crystal","wafer"},"macro detail","close-up macro photograph, visible physical material and realistic optical depth"),
      ({"river","ocean","landscape","mountain","forest","city","desert","planet","valley","sky","coast","building","factory","street","bridge"},"establishing view","wide environmental shot with natural scale, perspective and atmospheric light"),
      ({"person","people","worker","scientist","engineer","doctor","teacher","student","family","human","man","woman","team","hands"},"human / observational","candid documentary photograph, natural expression or hands performing the relevant task"),
      ({"run","runs","moving","moves","flows","racing","driving","falling","working","operating","motion","launch","travels"},"action illustration","decisive moment of action, natural perspective, realistic motion cues"),
      ({"product","device","tool","camera","machine","phone","computer","equipment","motor"},"object / product","real product photography, eye-level three-quarter view with contextual surroundings"),
    ]
    best=max(categories,key=lambda c: (len(scene&c[0]),len(topic&c[0])))
    if ("inside" in scene or "close" in scene or "detail" in scene or "tiny" in scene) and scene&categories[0][0]:best=categories[0]
    if not (scene|topic)&best[0]:intent,camera="contextual B-roll","documentary medium shot, specific real-world setting and subject"
    else:_,intent,camera=best
    prompt=f"Photographic documentary still: {line}. Topic: {title}. Natural light, authentic materials, coherent real-world scene, no words or graphics."
    # Concrete subject-first prompts for common optical equipment. The graphic
    # scene itself remains a schematic rather than a claim of photographic truth.
    if "camera" in (scene|topic) and "lens" in scene:
        prompt="Black DSLR digital camera with a large round glass camera lens facing the viewer, real camera body on a dark tabletop, sharp professional product photograph, natural soft studio lighting."
    elif "camera" in (scene|topic) and "sensor" in scene:
        intent="macro detail";camera="close macro view of a camera sensor, realistic materials and soft light"
        prompt="Macro product photograph of an exposed digital camera body with a rectangular silver CMOS image sensor chip inside the lens mount, authentic electronic camera hardware, natural studio light."
    return dict(route="photo",visual_intent=intent,rationale=f"Concrete illustrative scene; {intent} selected from scene and topic terms. Local neural still with camera movement, not live footage.",labels=[],values=[],camera=camera,prompt=prompt,title=compact(line,90))
