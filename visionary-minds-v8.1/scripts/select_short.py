"""Prepare original, offline narration for one-click/daily Shorts production.

The checked-in editorial bank is intentionally finite: no hosted LLM, invented
statistics, scraping, or automatic publishing. Add reviewed entries to expand it.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BANK = ROOT / "projects" / "auto-topics.json"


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
        key = " ".join(title.lower().split())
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


def select(bank: list[dict], run_number: int) -> dict:
    if type(run_number) is not int or run_number < 1:
        raise ValueError("Workflow run number must be a positive integer.")
    validate_bank(bank)
    # Run number is stable across GitHub retries, unlike run_attempt or a random seed.
    index = (run_number - 1) % len(bank)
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


def prepare(bank_path: Path, run_number: int, output: Path) -> dict:
    selected = select(json.loads(bank_path.read_text(encoding="utf-8")), run_number)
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
    args = parser.parse_args()
    result = prepare(args.bank, args.run_number, args.output_dir)
    print(f"Auto-selected: {result['title']} [{result['catalog_index']}/{result['catalog_size']}]")


if __name__ == "__main__":
    main()
