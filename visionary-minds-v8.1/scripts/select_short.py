"""Prepare original, offline narration for one-click/daily Shorts production.

The checked-in editorial bank is intentionally finite: no hosted LLM, invented
statistics, scraping, or automatic publishing. Add reviewed entries to expand it.
"""
from __future__ import annotations

import argparse
import json
import os
import unicodedata
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BANK = ROOT / "projects" / "auto-topics.json"


EXPECTED_CHANNEL = "UCUif86W5smT3g6hLVkVuybQ"


def title_key(title: str) -> str:
    """Compare title text independently of hashtags, punctuation and casing."""
    title = unicodedata.normalize("NFKC", title).casefold()
    title = re.sub(r"#\w+", " ", title)
    return " ".join(re.findall(r"\w+", title))


def _json_request(url: str, *, form: dict | None = None, token: str = "") -> dict:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    request = Request(url, data=urlencode(form).encode() if form is not None else None, headers=headers)
    try:
        with urlopen(request, timeout=30) as response:
            result = json.load(response)
    except Exception:
        raise RuntimeError("Cannot verify YouTube title history; automatic publication blocked.") from None
    if not isinstance(result, dict):
        raise RuntimeError("Invalid YouTube history response.")
    return result


def channel_titles() -> list[str]:
    """Read existing titles via the already-authorized YouTube OAuth account."""
    if os.getenv("VM_FREE_TIER_CONFIRMED") != "1":
        raise RuntimeError("Existing free-tier confirmation is required.")
    env = {k: os.getenv(v, "") for k, v in {"client_id":"YOUTUBE_CLIENT_ID", "client_secret":"YOUTUBE_CLIENT_SECRET", "refresh_token":"YOUTUBE_REFRESH_TOKEN"}.items()}
    if not all(env.values()):
        raise RuntimeError("Existing YouTube OAuth credentials are required.")
    token = _json_request("https://oauth2.googleapis.com/token", form={**env, "grant_type":"refresh_token"}).get("access_token")
    if not isinstance(token, str) or not token:
        raise RuntimeError("YouTube history authorization unavailable.")
    def api(resource: str, params: dict) -> dict:
        return _json_request("https://www.googleapis.com/youtube/v3/" + resource + "?" + urlencode(params), token=token)
    channels = api("channels", {"part":"contentDetails", "mine":"true"}).get("items", [])
    if not isinstance(channels, list) or len(channels) != 1 or channels[0].get("id") != EXPECTED_CHANNEL:
        raise RuntimeError("Connected YouTube account does not match MindBlownFacts; publication blocked.")
    playlist = channels[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
    if not isinstance(playlist, str) or not playlist:
        raise RuntimeError("Channel upload playlist unavailable.")
    titles, page, seen = [], None, set()
    for _ in range(100):
        params = {"part":"snippet", "playlistId":playlist, "maxResults":"50"}
        if page:
            params["pageToken"] = page
        data = api("playlistItems", params)
        items = data.get("items")
        if not isinstance(items, list):
            raise RuntimeError("YouTube title history is incomplete.")
        for item in items:
            title = item.get("snippet", {}).get("title")
            if not isinstance(title, str):
                raise RuntimeError("YouTube returned an invalid upload title.")
            titles.append(title)
        page = data.get("nextPageToken")
        if not page:
            return titles
        if not isinstance(page, str) or page in seen:
            raise RuntimeError("Invalid YouTube upload pagination.")
        seen.add(page)
    raise RuntimeError("YouTube title history exceeded the safety limit; publication blocked.")


def word_count(text: str) -> int:
    return len(re.findall(r"[\w]+(?:['’-][\w]+)*", text, flags=re.UNICODE))


def validate_bank(raw: object) -> list[dict]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("Topic bank must be a non-empty list.")
    ids, titles = set(), set()
    for row in raw:
        if not isinstance(row, dict) or set(row) != {"id", "category", "title", "shots"}:
            raise ValueError("Each topic needs exactly id, category, title and shots.")
        ident, category, title, shots = (row[k] for k in ("id", "category", "title", "shots"))
        if not isinstance(ident, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", ident):
            raise ValueError("Topic id must be a safe slug.")
        if not isinstance(title, str) or not title.strip() or len(title) > 150 or "\n" in title:
            raise ValueError(f"Invalid title for {ident}.")
        if not isinstance(category, str) or not category.strip() or len(category) > 60:
            raise ValueError(f"Invalid category for {ident}.")
        key = title_key(title)
        if not key:
            raise ValueError(f"Invalid normalized title for {ident}.")
        if ident in ids or key in titles:
            raise ValueError("Topic IDs and titles must be unique.")
        ids.add(ident)
        titles.add(key)
        if not isinstance(shots, list) or not 4 <= len(shots) <= 7:
            raise ValueError(f"{ident}: use four to seven shots.")
        if any(not isinstance(s, str) or "\n" in s or "\r" in s
               or not 5 <= word_count(s) <= 26 for s in shots):
            raise ValueError(f"{ident}: each spoken shot needs 5–26 words on one line.")
        if not 35 <= word_count(" ".join(shots)) <= 120:
            raise ValueError(f"{ident}: use 35–120 total words for a concise Short.")
    return raw


def select(bank: list[dict], run_number: int, existing_titles: list[str] | None = None) -> dict:
    if type(run_number) is not int or run_number < 1:
        raise ValueError("Workflow run number must be a positive integer.")
    validate_bank(bank)
    # Run number is stable across GitHub retries, unlike run_attempt or a random seed.
    index = (run_number - 1) % len(bank)
    if existing_titles is not None:
        blocked = {title_key(title) for title in existing_titles}
        for offset in range(len(bank)):
            candidate = (index + offset) % len(bank)
            if title_key(bank[candidate]["title"]) not in blocked:
                index = candidate
                break
        else:
            raise ValueError("No unused titles remain in the reviewed topic bank; publication blocked.")
    row = bank[index]
    return {
        "mode": "auto", "topic_id": row["id"], "title": row["title"],
        "category": row["category"], "shots": row["shots"],
        "run_number": run_number, "catalog_index": index + 1,
        "catalog_size": len(bank),
        "script_source": "bundled original editorial topic bank",
        "trend_research_performed": False,
        "youtube_publishing": False,
    }


def prepare(bank_path: Path, run_number: int, output: Path, existing_titles: list[str] | None = None) -> dict:
    selected = select(json.loads(bank_path.read_text(encoding="utf-8")), run_number, existing_titles)
    output.mkdir(parents=True, exist_ok=True)
    (output / "topic.txt").write_text(selected["title"] + "\n", encoding="utf-8")
    (output / "narration.txt").write_text("\n".join(selected["shots"]) + "\n", encoding="utf-8")
    (output / "selection.json").write_text(
        json.dumps(selected, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return selected


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-number", required=True, type=int)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--bank", default=DEFAULT_BANK, type=Path)
    parser.add_argument("--check-channel", action="store_true", help="Exclude titles already uploaded to MindBlownFacts.")
    args = parser.parse_args()
    result = prepare(args.bank, args.run_number, args.output_dir, channel_titles() if args.check_channel else None)
    print(f"Auto-selected: {result['title']} [{result['catalog_index']}/{result['catalog_size']}]")


if __name__ == "__main__":
    main()
