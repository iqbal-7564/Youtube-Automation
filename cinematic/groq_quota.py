
"""Shared Groq free-tier request budget."""

import os
import json
import time
import logging
from pathlib import Path
from datetime import datetime, timezone

import requests

log = logging.getLogger(__name__)

MAX_REQUESTS_MINUTE = 10
MAX_REQUESTS_DAY = 100
MAX_REQUESTS_RUN = MAX_REQUESTS_DAY
MAX_TOKENS_MINUTE = 8000
MAX_TOKENS_DAY = 200000
MIN_INTERVAL = 6

STATE = Path(__file__).resolve().parents[1] / "logs" / "groq_quota.json"

ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"

_run_requests = 0


class GroqDeferred(SystemExit):
    """Stop production safely without retrying exhausted quota."""


def _stop(reason):
    log.warning("GROQ DEFERRED: %s", reason)
    raise GroqDeferred(reason)


def _load():
    if not STATE.exists():
        return {"events": [], "blocked_until": 0}

    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
        if not isinstance(data.get("events"), list):
            raise ValueError("Invalid quota state")
        return data
    except Exception:
        _stop("Quota state unreadable; refusing untracked requests")


def _save(data):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(STATE)


def _estimate(payload):
    """Estimate tokens with safety margin."""

    prompt = json.dumps(
        payload.get("messages", []),
        ensure_ascii=False
    )

    completion = int(
        payload.get(
            "max_completion_tokens",
            payload.get("max_tokens", 1024)
        )
    )

    try:
        import tiktoken

        encoding = tiktoken.get_encoding("o200k_harmony")

        prompt_tokens = len(
            encoding.encode(
                prompt,
                disallowed_special=()
            )
        )

        prompt_tokens = int(prompt_tokens)

    except Exception:
        # Retain conservative accounting if tokenizer unavailable.
        prompt_tokens = len(prompt.encode("utf-8"))

    return prompt_tokens + completion + 128


def post(url, *args, **kwargs):
    global _run_requests

    # Other APIs retain their original behavior.
    if str(url).rstrip("/") != ENDPOINT:
        return requests.post(url, *args, **kwargs)

    if os.getenv("VM_FREE_TIER_CONFIRMED") != "1":
        _stop("Free-tier confirmation missing")

    model = os.getenv("GROQ_MODEL", "").strip()

    if not model:
        _stop("Groq model missing")

    payload = kwargs.get("json")

    if not isinstance(payload, dict):
        _stop("Unsupported Groq request payload")

    payload = dict(payload)
    payload["model"] = model
    kwargs["json"] = payload

    # Explicit credential selection; one shared quota, no rate-limit failover.
    slot = os.getenv("VM_GROQ_KEY_SLOT", "1")
    if slot not in ("1", "2"):
        _stop("Invalid Groq credential slot")
    key = os.getenv("GROQ_API_KEY_" + slot, "").strip()
    if not key:
        _stop("Selected Groq credential missing")
    headers = dict(kwargs.get("headers") or {})
    headers = {k: v for k, v in headers.items() if k.lower() != "authorization"}
    headers["Authorization"] = "Bearer " + key
    kwargs["headers"] = headers
    if _run_requests >= MAX_REQUESTS_RUN:
        _stop("Per-run request budget reached")
    estimate = _estimate(payload)

    log.info(
        "Groq request estimate: %d tokens; internal limit=%d",
        estimate, MAX_TOKENS_MINUTE
    )

    if estimate > MAX_TOKENS_MINUTE:
        _stop("Single request exceeds provider token budget")


    while True:
        now = time.time()
        data = _load()

        if now < data.get("blocked_until", 0):
            _stop("Provider cooldown is active")

        events = [
            e for e in data["events"]
            if now - e["time"] < 86400
        ]

        data["events"] = events

        if len(events) >= MAX_REQUESTS_DAY:
            _stop("Daily request budget reached")

        daily_tokens = sum(e["tokens"] for e in events)

        if daily_tokens + estimate > MAX_TOKENS_DAY:
            _stop("Daily token budget reached")

        recent = [
            e for e in events
            if now - e["time"] < 60
        ]

        wait = 0

        if events:
            wait = max(
                wait,
                MIN_INTERVAL - (now - events[-1]["time"])
            )

        if recent and (
            len(recent) >= MAX_REQUESTS_MINUTE
            or sum(e["tokens"] for e in recent) + estimate
                > MAX_TOKENS_MINUTE
        ):
            wait = max(
                wait,
                61 - (now - recent[0]["time"])
            )

        if wait > 0:
            log.info("Groq quota pacing: %.1fs", wait)
            time.sleep(wait)
            continue

        break

    event = {"time": time.time(), "tokens": estimate}
    data["events"].append(event)

    # Reserve budget before making the network request.
    _save(data)
    _run_requests += 1

    log.info(
        "Groq budget: run=%d/%d rolling-day=%d/%d",
        _run_requests,
        MAX_REQUESTS_RUN,
        len(data["events"]),
        MAX_REQUESTS_DAY
    )

    response = requests.post(url, *args, **kwargs)

    if response.status_code == 429:
        try:
            retry = float(response.headers.get("Retry-After", "900"))
        except (ValueError, TypeError):
            retry = 900

        data["blocked_until"] = time.time() + max(60, retry)
        _save(data)

        try:
            error = response.json().get("error", {})
            log.warning(
                "Groq error type=%s code=%s",
                error.get("type"),
                error.get("code")
            )
        except Exception:
            pass

        _stop("HTTP 429: provider rate limit; production postponed")

    if response.status_code == 400:
        try:
            error = response.json().get("error", {})
            log.warning("Groq HTTP 400: type=%s code=%s", error.get("type"), error.get("code"))
        except Exception:
            pass

    if response.status_code in (401, 403, 404):
        _stop("Groq access/configuration HTTP " + str(response.status_code))

    if response.ok:
        try:
            actual = response.json().get("usage", {}).get("total_tokens")

            if isinstance(actual, int) and actual > 0:
                event["tokens"] = actual
                event["reserved_tokens"] = estimate
                event["usage_verified"] = True
                _save(data)
        except Exception:
            pass

    return response
