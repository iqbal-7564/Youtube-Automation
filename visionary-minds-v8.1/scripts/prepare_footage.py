"""Fetch only curated, checksum-pinned public footage before offline rendering."""
import argparse,json,sys,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from studio.v9.editorial import digest

def prepare(topic,out,manifest=ROOT/"projects/v9-public-footage.json"):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);rows=[]
    for entry in json.loads(Path(manifest).read_text()):
        if topic.strip().casefold()!=entry["topic"].casefold():continue
        row=dict(entry);row.pop("topic");url=row.pop("download_url");size=row.pop("bytes");start=row.pop("start_seconds");end=row.pop("end_seconds")
        target=out/row["path"]
        if not target.is_file() or target.stat().st_size!=size or digest(target)!=row["sha256"]:
            temp=target.with_suffix(".part")
            try:
                subprocess.run(["curl","--fail","--location","--proto","=https","--max-time","120","--max-filesize",str(size),"--user-agent","VisionaryMinds/9.0 educational video production",url,"-o",str(temp)],check=True)
                if temp.stat().st_size!=size or digest(temp)!=row["sha256"]:raise ValueError("Public footage checksum mismatch")
                temp.replace(target)
            except (OSError,subprocess.SubprocessError,ValueError) as exc:
                temp.unlink(missing_ok=True)
                print(f"Footage unavailable; using explicitly labeled illustrations: {exc}",file=sys.stderr)
                continue
        # Remove filmed source's opening/end title cards. Keep the original hash pinned;
        # catalog hashes the actual trimmed media used by the director.
        clip=out/(target.stem+"-editorial.mp4")
        subprocess.run(["ffmpeg","-v","error","-y","-ss",str(start),"-i",str(target),"-t",str(end-start),"-an","-c:v","libx264","-preset","veryfast","-crf","18","-threads","3",str(clip)],check=True)
        row["path"]=clip.name;row["sha256"]=digest(clip)
        rows.append(row)
    catalog=out/"catalog.json";catalog.write_text(json.dumps(rows,indent=2),encoding="utf-8")
    print(f"Verified footage assets: {len(rows)}")
    return catalog

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--topic",required=True);p.add_argument("--output-dir",required=True);a=p.parse_args();prepare(a.topic,a.output_dir)
