"""Publish a technically verified Short using the channel's existing YouTube OAuth.

No generation API key, no scheduled public upload before the designated slot, and no
second insert following an ambiguous upload attempt. OAuth secrets and resumable
session URLs are never printed or included in artifacts.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.schedule_upload import ensure_future, parse, validate_publication
from scripts.render_short import check_short_result

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def clean(text: str, limit: int) -> str:
    return "".join(c for c in text if c not in "<>" and (c >= " " or c in "\n\t"))[:limit].strip()


def metadata(report: dict, selection: dict, publish_at: str | None, made_for_kids: bool) -> dict:
    title = clean(report.get("title", ""), 90)
    if not title:
        raise ValueError("Missing video title.")
    script = "\n".join(selection.get("shots", []))
    category = clean(selection.get("category", "education"), 60) or "education"
    description = (title + "\n\n" + clean(script, 2200)
                   + "\n\nIllustrative visuals and narration produced with local AI tools. "
                     "Generated imagery is not documentary footage.\n\n"
                     "#Shorts #VisionaryMinds #Education")
    credits=[]
    for item in report.get("v9",{}).get("footage",[]):
        if item.get("selected"):
            credit=f'{item["creator"]} | {item["license"]} | {item["source_url"]}'
            if credit not in credits:credits.append(credit)
    if credits:
        credit_text="\n\nLicensed real footage credits:\n"+"\n".join(credits)
        if len(description)+len(credit_text)>4000:raise ValueError("Footage attribution exceeds description limit.")
        description+=credit_text
    music=report.get("music")
    if isinstance(music,dict):description=(description+"\n\nMusic: "+clean(music.get("credit",""),500))[:4900]
    status = {"privacyStatus": "private" if publish_at is not None else "public",
              "containsSyntheticMedia": True, "selfDeclaredMadeForKids": made_for_kids}
    if publish_at is not None:
        status["publishAt"] = publish_at
    return {"snippet": {"title": title + " #Shorts", "description": description[:4000],
                        "tags": ["Visionary Minds", "Shorts", "education", category],
                        "categoryId": "27", "defaultLanguage": "en"},
            "status": status}


def preflight(video: Path, report: dict, claim: dict) -> None:
    validate_publication(claim)
    if claim.get("status") != "claimed_before_upload":
        raise ValueError("Valid publication-slot claim required.")
    if (report.get("preview") is not False or report.get("injected_test_backend") is not False
        or report.get("format") != "shorts" or report.get("published") is not False):
        raise RuntimeError("Only final, genuine, unpublished Shorts are eligible.")
    if (not video.is_file() or not video.stat().st_size
        or digest(video) != report.get("sha256") or report["sha256"] != claim.get("video_sha256")):
        raise RuntimeError("Video digest mismatch or missing video.")
    check_short_result(report, video)


def _request(session, method: str, url: str, **kwargs):
    import requests
    try:
        return session.request(method, url, allow_redirects=False, **kwargs)
    except requests.RequestException:
        # URLs for resumable sessions contain confidential capability parameters.
        raise RuntimeError("Network request failed; inspect the slot claim and YouTube Studio.") from None


def ensure_upload_url(url: str) -> None:
    p = urlparse(url)
    if (p.scheme != "https" or p.hostname not in
        {"www.googleapis.com", "youtube.googleapis.com", "upload.youtube.com"}
        or p.username or p.password or p.port not in (None, 443)):
        raise RuntimeError("Unexpected resumable upload endpoint.")


def validate_upload_status(status: dict) -> None:
    if status.get("privacyStatus") == "private" and status.get("publishAt"):
        ensure_future(parse(status["publishAt"]))
    elif (status.get("privacyStatus") == "public" and "publishAt" not in status
          and os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"):
        return
    else:
        raise RuntimeError("Invalid or unauthorized upload visibility.")


def upload(video: Path, body: dict, session) -> dict:
    secrets = {k: os.getenv(v, "") for k, v in
               {"client_id": "YOUTUBE_CLIENT_ID", "client_secret": "YOUTUBE_CLIENT_SECRET",
                "refresh_token": "YOUTUBE_REFRESH_TOKEN"}.items()}
    if not all(secrets.values()) or os.getenv("VM_FREE_TIER_CONFIRMED") != "1":
        raise RuntimeError("Existing YouTube OAuth or free-tier confirmation is missing.")
    if os.getenv("GITHUB_REF") != "refs/heads/main":
        raise RuntimeError("Publishing is restricted to main.")
    response = _request(session, "POST", TOKEN_URL, data={**secrets,"grant_type":"refresh_token"}, timeout=30)
    if response.status_code != 200:
        raise RuntimeError(f"YouTube OAuth refresh failed (HTTP {response.status_code}).")
    token = response.json().get("access_token")
    if not token:
        raise RuntimeError("YouTube OAuth response did not include an access token.")
    validate_upload_status(body["status"])
    size = video.stat().st_size
    response = _request(session, "POST", UPLOAD_URL,
                        params={"uploadType":"resumable","part":"snippet,status","notifySubscribers":"false"},
                        headers={"Authorization":f"Bearer {token}",
                                 "Content-Type":"application/json; charset=UTF-8",
                                 "X-Upload-Content-Type":"video/mp4","X-Upload-Content-Length":str(size)},
                        json=body, timeout=45)
    if response.status_code not in (200, 201):
        raise RuntimeError(f"YouTube rejected upload initialization (HTTP {response.status_code}).")
    location = response.headers.get("Location", "")
    ensure_upload_url(location)
    # Recheck immediately before sending bytes. Do not create a new insert if
    # upload completion is ambiguous. The durable slot claim blocks later retries.
    validate_upload_status(body["status"])
    try:
        with video.open("rb") as f:
            response = _request(session, "PUT", location, data=f,
                                headers={"Authorization":f"Bearer {token}",
                                         "Content-Type":"video/mp4",
                                         "Content-Length":str(size),
                                         "Content-Range":f"bytes 0-{size-1}/{size}"},
                                timeout=(30, 300))
    except RuntimeError:
        response = _request(session, "PUT", location, data=b"",
                            headers={"Authorization":f"Bearer {token}",
                                     "Content-Length":"0","Content-Range":f"bytes */{size}"},
                            timeout=30)
    # Confirm a completed upload using only the original session, if the
    # service returned an incomplete/ambiguous response.
    if response.status_code == 308 or response.status_code >= 500:
        response = _request(session, "PUT", location, data=b"",
                            headers={"Authorization":f"Bearer {token}",
                                     "Content-Length":"0","Content-Range":f"bytes */{size}"},
                            timeout=30)
    if response.status_code not in (200, 201):
        raise RuntimeError(f"Upload not confirmed (HTTP {response.status_code}); do not retry the insert blindly. Check YouTube Studio.")
    return response.json()


def publish(video: Path, report_path: Path, claim_path: Path, selection_path: Path | None,
            receipt: Path, *, made_for_kids: bool = False, session=None) -> dict:
    import requests
    if receipt.exists():
        raise RuntimeError("An upload receipt already exists.")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    claim = json.loads(claim_path.read_text(encoding="utf-8"))
    preflight(video, report, claim)
    selection = json.loads(selection_path.read_text(encoding="utf-8")) if selection_path and selection_path.is_file() else {}
    body = metadata(report, selection, claim["publish_at"], made_for_kids)
    result = upload(video, body, session or requests.Session())
    video_id = result.get("id", "")
    if not isinstance(video_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise RuntimeError("YouTube response did not provide a valid video ID; check Studio.")
    status = result.get("status") or {}
    immediate = claim.get("publication_mode") == "manual"
    if immediate:
        confirmed = status.get("privacyStatus") == "public" and not status.get("publishAt")
    else:
        try:
            confirmed = status.get("privacyStatus") == "private" and parse(status["publishAt"]) == parse(claim["publish_at"])
        except (ValueError, KeyError, TypeError):
            confirmed = False
    record = {"video_id":video_id,"url":f"https://youtu.be/{video_id}",
              "studio_url":f"https://studio.youtube.com/video/{video_id}/edit",
              "title":body["snippet"]["title"],"publication_at":claim["publish_at"],
              "publication_mode":"manual" if immediate else "scheduled",
              "schedule_confirmed":bool(confirmed and not immediate),
              "public_upload_confirmed":bool(confirmed and immediate), "slot_key":claim["slot_key"],
              "video_sha256":report["sha256"],"synthetic_media_disclosed":True,
              "technical_qa_passed":True,"human_review_completed":False,
              "recorded_at":datetime.now(timezone.utc).isoformat()}
    receipt.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    if not confirmed:
        raise RuntimeError("Video uploaded, but YouTube did not confirm the requested visibility/schedule. Check Studio: " + record["studio_url"])
    if immediate:
        print("YouTube public upload confirmed:", record["url"])
    else:
        print("YouTube scheduled publication:", record["publication_at"], record["url"])
    return record


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    for opt in ("video","report","claim","receipt"):
        p.add_argument("--"+opt, type=Path, required=True)
    p.add_argument("--selection", type=Path)
    a = p.parse_args()
    audience = os.getenv("YOUTUBE_MADE_FOR_KIDS", "").lower() # preserve legacy default
    if audience not in ("", "true", "false"):
        raise ValueError("YOUTUBE_MADE_FOR_KIDS must be true or false.")
    result = publish(a.video, a.report, a.claim, a.selection, a.receipt, made_for_kids=audience=="true")
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as f:
            if result["public_upload_confirmed"]:
                f.write(f"\n### YouTube public upload confirmed\n\n[{result['video_id']}]({result['url']}) — immediate publication\n")
            else:
                f.write(f"\n### YouTube scheduled successfully\n\n[{result['video_id']}]({result['studio_url']}) — {result['publication_at']} UTC\n")


if __name__ == "__main__":
    main()
