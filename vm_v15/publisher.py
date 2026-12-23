
"""Publish a validated V1.5 video using existing YouTube OAuth."""
import argparse
import json
import os
from pathlib import Path
import requests


def publish(video, report_path):
    if os.getenv("VM_PUBLISH") != "1":
        raise RuntimeError("Publishing disabled")

    if os.getenv("VM_FREE_TIER_CONFIRMED") != "1":
        raise RuntimeError("Free-tier confirmation missing")

    report = json.loads(report_path.read_text(encoding="utf-8"))

    if report.get("technical_pass") is not True:
        raise RuntimeError("Technical quality gate failed")

    if not any(s.get("used_stock") is True for s in report["visuals"]):
        raise RuntimeError("Background footage quality gate failed")

    if not video.is_file() or video.stat().st_size == 0:
        raise RuntimeError("Video missing")

    receipt = video.with_suffix(".youtube.json")
    pending = video.with_suffix(".youtube.pending.json")

    if receipt.exists() or pending.exists():
        raise RuntimeError("Previous upload attempt exists; check YouTube Studio")

    credentials = {
        "client_id": os.getenv("YOUTUBE_CLIENT_ID"),
        "client_secret": os.getenv("YOUTUBE_CLIENT_SECRET"),
        "refresh_token": os.getenv("YOUTUBE_REFRESH_TOKEN"),
        "grant_type": "refresh_token"
    }

    if not all(credentials.values()):
        raise RuntimeError("YouTube OAuth credentials missing")

    topic = report.get("topic")
    if not isinstance(topic, str) or not topic.strip():
        raise RuntimeError("Missing production topic")

    title = topic[:90].strip() + " #Shorts"
    description = topic + "\n\n"

    plan = report.get("plan", {})
    if isinstance(plan, dict):
        description += "\n".join(
            s.get("line", "") for s in plan.get("scenes", [])
        )

    description += "\n\nResearch sources:\n"
    for source in report.get("evidence", []):
        if isinstance(source, dict):
            description += source.get("url", "") + "\n"

    description += "\n#Shorts #VisionaryMinds #Educational #Facts"

    response = requests.post(
        "https://oauth2.googleapis.com/token",
        data=credentials,
        timeout=30
    )
    if not response.ok:
        raise RuntimeError("OAuth refresh failed: HTTP " + str(response.status_code))

    token = response.json()["access_token"]
    size = video.stat().st_size

    response = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos",
        params={
            "uploadType": "resumable",
            "part": "snippet,status",
            "notifySubscribers": "false"
        },
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "X-Upload-Content-Type": "video/mp4",
            "X-Upload-Content-Length": str(size)
        },
        json={
            "snippet": {
                "title": title,
                "description": description[:4900],
                "tags": ["Visionary Minds", "educational", "facts", "shorts"],
                "categoryId": "27",
                "defaultLanguage": "en"
            },
            "status": {
                "privacyStatus": "public",
                "selfDeclaredMadeForKids": False
            }
        },
        timeout=30
    )

    if not response.ok:
        raise RuntimeError("YouTube upload initialization failed: HTTP " + str(response.status_code))

    location = response.headers.get("Location")
    if not location:
        raise RuntimeError("Missing upload session")

    pending.write_text(
        json.dumps({"status": "upload_started", "title": title}),
        encoding="utf-8"
    )

    with video.open("rb") as f:
        result = requests.put(
            location,
            headers={
                "Content-Type": "video/mp4",
                "Content-Length": str(size)
            },
            data=f,
            timeout=600
        )

    if result.status_code not in (200, 201):
        raise RuntimeError("YouTube upload failed: HTTP " + str(result.status_code))

    video_id = result.json()["id"]
    receipt.write_text(json.dumps({
        "video_id": video_id,
        "url": "https://youtu.be/" + video_id,
        "requested_privacy": "public",
        "title": title
    }, indent=2), encoding="utf-8")

    pending.unlink(missing_ok=True)
    print("YOUTUBE UPLOADED: https://youtu.be/" + video_id)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    publish(args.video, args.report)
