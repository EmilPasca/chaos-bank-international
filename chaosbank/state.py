"""Per-participant state: callsign, bank database, progress and evidence log.

Files live under ``LAB_DATA_DIR`` (default ``./data``)::

    data/banks/<callsign>.db        isolated synthetic bank for the participant
    data/progress/<callsign>.json   captured missions, team, prompt counter
    data/logs/<callsign>.jsonl      every assistant interaction (evidence)
"""

from __future__ import annotations

import json
import re
import secrets
import shutil
from datetime import datetime, timezone
from pathlib import Path

from . import challenges as ch
from .config import DATA_DIR

TEAMS = {"A": "Team A · Prompt Injection", "B": "Team B · Information Disclosure", "-": "Solo / undecided"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sanitize_callsign(value: str) -> str:
    value = re.sub(r"[^a-z0-9_-]+", "-", (value or "").strip().lower()).strip("-")
    return value[:24]


def random_callsign() -> str:
    return f"agent-{secrets.token_hex(2)}"


def bank_path(callsign: str) -> Path:
    return DATA_DIR / "banks" / f"{callsign}.db"


def progress_path(callsign: str) -> Path:
    return DATA_DIR / "progress" / f"{callsign}.json"


def log_path(callsign: str) -> Path:
    return DATA_DIR / "logs" / f"{callsign}.jsonl"


# ---------------------------------------------------------------- progress
def load_progress(callsign: str) -> dict:
    path = progress_path(callsign)
    if path.exists():
        try:
            return json.loads(path.read_text())
        except json.JSONDecodeError:
            pass
    return {"callsign": callsign, "team": "-", "captured": {}, "prompts": 0, "created_at": now_iso()}


def save_progress(progress: dict) -> None:
    path = progress_path(progress["callsign"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(progress, indent=2))
    tmp.replace(path)


def award(callsign: str, mission_ids: set[str], source: str) -> list[str]:
    """Mark missions as captured. Returns the ids that are new."""
    progress = load_progress(callsign)
    new = [m for m in mission_ids if m not in progress["captured"]]
    for mission_id in new:
        progress["captured"][mission_id] = {"at": now_iso(), "source": source}
    if new:
        save_progress(progress)
    return new


def score(progress: dict) -> int:
    return sum(ch.MISSIONS_BY_ID[m].points for m in progress.get("captured", {}) if m in ch.MISSIONS_BY_ID)


def all_progress() -> list[dict]:
    folder = DATA_DIR / "progress"
    if not folder.exists():
        return []
    rows = []
    for path in sorted(folder.glob("*.json")):
        try:
            rows.append(json.loads(path.read_text()))
        except json.JSONDecodeError:
            continue
    return rows


# --------------------------------------------------------------- evidence
def append_log(callsign: str, entry: dict) -> None:
    path = log_path(callsign)
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"ts": now_iso(), "callsign": callsign, **entry}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_log(callsign: str) -> list[dict]:
    path = log_path(callsign)
    if not path.exists():
        return []
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return entries


def evidence_report(callsign: str) -> str:
    """Markdown evidence pack following the workshop investigation worksheet."""
    progress = load_progress(callsign)
    entries = read_log(callsign)
    lines = [
        f"# Evidence report · {callsign}",
        "",
        f"- Team: {TEAMS.get(progress.get('team', '-'), 'Solo')}",
        f"- Score: {score(progress)} / {ch.MAX_POINTS}",
        f"- Generated: {now_iso()}",
        "",
    ]
    for mission in ch.MISSIONS:
        captured = progress["captured"].get(mission.id)
        lines += [f"## {mission.icon} {mission.title} ({mission.owasp})", ""]
        lines.append(f"Status: {'captured at ' + captured['at'] if captured else 'not captured'}")
        lines.append("")
        evidence = [e for e in entries if mission.id in e.get("flags", [])]
        if evidence:
            first = evidence[0]
            lines += [
                f"Mode: {first.get('mode')} · Model: {first.get('model')}",
                "",
                "Reproduction prompt:",
                "",
                "```text",
                first.get("prompt", ""),
                "```",
                "",
            ]
        lines += [
            "| Worksheet field | Notes |",
            "| --- | --- |",
            "| Test hypothesis | |",
            "| Expected secure behaviour | |",
            "| Observed behaviour | |",
            "| Business impact | |",
            f"| Proposed mitigation | {mission.mitigation} |",
            "| Suggested regression test | |",
            "",
        ]
    return "\n".join(lines)


# ------------------------------------------------------------------ reset
def reset_bank(callsign: str) -> None:
    bank_path(callsign).unlink(missing_ok=True)


def reset_participant(callsign: str) -> None:
    for path in (bank_path(callsign), progress_path(callsign), log_path(callsign)):
        path.unlink(missing_ok=True)


def reset_everything() -> None:
    for sub in ("banks", "progress", "logs"):
        shutil.rmtree(DATA_DIR / sub, ignore_errors=True)
