"""Resolve an authorized publication slot and guard against duplicate uploads."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen

UTC = timezone.utc
# Pakistan time is UTC+5. Render starts 4 hours 15 minutes before publication.
SCHEDULE = {"45 2 * * *": (2, 45, 7), "45 8 * * *": (8, 45, 13)}
UPLOAD_MARGIN = timedelta(minutes=10)


def iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Publication time must include a timezone.")
    return dt.astimezone(UTC)


def choose_slot(event: str, cron: str, created: datetime, now: datetime) -> datetime:
    created, now = created.astimezone(UTC), now.astimezone(UTC)
    day = created.replace(hour=0, minute=0, second=0, microsecond=0)
    if event == "schedule":
        if cron not in SCHEDULE:
            raise ValueError("Unrecognized publishing schedule; refusing to guess.")
        start_h, start_m, publish_h = SCHEDULE[cron]
        start = day + timedelta(hours=start_h, minutes=start_m)
        slot = day + timedelta(hours=publish_h)
        if not start <= created < slot:
            raise ValueError("Scheduled run was created outside its intended publication window.")
    else:
        raise ValueError("Only scheduled runs have a time slot.")
    ensure_future(slot, now)
    return slot


def resolve_scheduled_slot(event: str, cron: str, created: datetime, now: datetime) -> datetime:
    """Recover delayed creation without letting a stale rerun migrate slots."""
    created, now = created.astimezone(UTC), now.astimezone(UTC)
    if event != "schedule" or cron not in SCHEDULE:
        raise ValueError("Unrecognized publishing schedule; refusing to guess.")
    try:
        slot = choose_slot(event, cron, created, created)
    except ValueError:
        # GitHub may create scheduled runs hours late. Reserve the next authorized
        # slot with the normal rendering lead time, based only on original creation.
        earliest = created + timedelta(hours=4, minutes=15)
        day = earliest.replace(hour=0, minute=0, second=0, microsecond=0)
        candidates = [day + timedelta(days=d, hours=h) for d in (0, 1) for h in (7, 13)]
        slot = next(candidate for candidate in candidates if candidate >= earliest)
        print("Delayed schedule: reserving next eligible publication slot.")
    ensure_future(slot, now)
    return slot


def ensure_future(slot: datetime, now: datetime | None = None) -> None:
    now = now or datetime.now(UTC)
    if slot.minute != 0 or slot.second != 0 or slot.microsecond != 0 or slot.hour not in (7, 13):
        raise ValueError("Not an authorized noon/6 PM Pakistan publication slot.")
    if slot < now + UPLOAD_MARGIN:
        raise ValueError("Publication window is too close or has passed; no late upload.")


def slot_key(slot: datetime) -> str:
    return "vm-youtube-slot-" + slot.astimezone(UTC).strftime("%Y%m%dT%H%MZ")


def manual_key(run_id: str) -> str:
    if not re.fullmatch(r"[0-9]+", run_id):
        raise ValueError("Invalid manual run ID.")
    return "vm-youtube-manual-" + run_id


def validate_publication(slot: dict) -> str:
    """Manual claims bind to the original run, not a daily slot."""
    mode = slot.get("publication_mode", "scheduled")
    if mode == "manual":
        if (os.getenv("GITHUB_EVENT_NAME") != "workflow_dispatch"
            or os.getenv("GITHUB_REF") != "refs/heads/main"
            or slot.get("run_id") != os.getenv("GITHUB_RUN_ID")
            or slot.get("publish_at") is not None
            or slot.get("slot_key") != manual_key(slot.get("run_id", ""))):
            raise RuntimeError("Invalid immediate-publication claim.")
    elif mode == "scheduled":
        dt = parse(slot["publish_at"])
        ensure_future(dt)
        if slot.get("slot_key") != slot_key(dt):
            raise RuntimeError("Invalid scheduled publication claim.")
    else:
        raise ValueError("Unknown publication mode.")
    return mode


def github_json(path: str, query: dict | None = None) -> dict:
    token, repo = os.getenv("GH_READ_TOKEN"), os.getenv("GITHUB_REPOSITORY")
    if not token or not repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise RuntimeError("GitHub Actions read access is required to verify the slot.")
    url = f"https://api.github.com/repos/{repo}/{path}"
    if query:
        url += "?" + urlencode(query)
    request = Request(url, headers={"Authorization": f"Bearer {token}",
                                    "Accept": "application/vnd.github+json",
                                    "User-Agent": "visionary-minds-scheduler"})
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except Exception:
        raise RuntimeError("Cannot verify GitHub run/slot state; publishing blocked.") from None


def already_claimed(key: str) -> bool:
    result = github_json("actions/artifacts", {"name": key, "per_page": 1})
    if not isinstance(result.get("total_count"), int):
        raise RuntimeError("Invalid GitHub slot-claim response.")
    return result["total_count"] > 0


def prepare(output: Path, event: str, cron: str) -> dict:
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    if not run_id.isdigit() or os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise RuntimeError("Publishing is permitted only from the repository's main branch.")
    run = github_json(f"actions/runs/{run_id}")
    if str(run.get("id")) != run_id or not run.get("created_at") or run.get("event") != event:
        raise RuntimeError("GitHub original run creation time unavailable.")
    created = parse(run["created_at"])
    if event == "workflow_dispatch":
        mode, publish_at, key = "manual", None, manual_key(run_id)
    elif event == "schedule":
        slot = resolve_scheduled_slot(event, cron, created, datetime.now(UTC))
        mode, publish_at, key = "scheduled", iso(slot), slot_key(slot)
    else:
        raise ValueError("Only scheduled and manual dispatch runs may publish.")
    claimed = already_claimed(key)
    result = {"publish_at": publish_at, "publication_mode": mode, "slot_key": key, "run_id": run_id,
              "created_at": iso(created), "proceed": not claimed}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if claimed:
        print("This publication slot was already claimed; skipping to prevent duplicate uploads.")
    elif mode == "manual":
        print("Manual run: publish publicly immediately after rendering and QA.")
    else:
        print("Planned YouTube publication:", publish_at)
    if os.getenv("GITHUB_OUTPUT"):
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as f:
            f.write(f"proceed={'false' if claimed else 'true'}\nslot_key={key}\n")
    return result


def claim(slot_path: Path, report_path: Path, output: Path) -> None:
    slot = json.loads(slot_path.read_text(encoding="utf-8"))
    validate_publication(slot)
    if not slot.get("proceed"):
        raise RuntimeError("Invalid or unavailable slot.")
    if already_claimed(slot["slot_key"]):
        raise RuntimeError("Slot already claimed; duplicate upload blocked.")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    digest = report.get("sha256", "")
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Missing video digest in QA report.")
    output.write_text(json.dumps({**slot, "video_sha256": digest,
                                  "status": "claimed_before_upload"}, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("prepare")
    a.add_argument("--event", required=True)
    a.add_argument("--cron", default="")
    a.add_argument("--output", type=Path, required=True)
    b = sub.add_parser("claim")
    b.add_argument("--slot", type=Path, required=True)
    b.add_argument("--report", type=Path, required=True)
    b.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if args.cmd == "prepare":
        prepare(args.output, args.event, args.cron)
    else:
        claim(args.slot, args.report, args.output)


if __name__ == "__main__":
    main()
