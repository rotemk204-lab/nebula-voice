"""Summary of logs/runs.jsonl: per model, how many steps you approved, cancelled or marked as a mistake.
    python training_log.py
Nothing is sent anywhere and nothing is trained: this only counts what the tool already wrote locally."""
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

LOG = Path(__file__).parent / "logs" / "runs.jsonl"
DONE = ("clicked", "typed", "pressed")  # you said yes and it happened


def kind(outcome: str) -> str:
    if outcome.startswith(DONE):
        return "approved"
    if outcome in ("cancelled", "wrong"):
        return outcome
    return "other"  # plan only, waited, stopped, not found, refused, screen changed...


def slow_parts(rows: list) -> dict:
    """{part: (median seconds, rows that have it)}, slowest first."""
    parts = defaultdict(list)
    for r in rows:
        for name, secs in (r.get("secs") or {}).items():
            parts[name].append(secs)
    return dict(sorted(((n, (median(v), len(v))) for n, v in parts.items()), key=lambda i: -i[1][0]))


def summary(rows: list) -> dict:
    out = defaultdict(Counter)
    for r in rows:
        k = kind(r.get("outcome", ""))
        out[r.get("model", "?")][k] += 1
        flags = r.get("flags") or {}
        if k == "approved" and flags.get("doubt"):
            out[r.get("model", "?")]["approved with doubt"] += 1
    return out


if __name__ == "__main__":
    rows = [json.loads(line) for line in LOG.open(encoding="utf-8")] if LOG.exists() else []
    print(f"{len(rows)} logged steps")
    for model, c in sorted(summary(rows).items()):
        print(f"{model}: approved {c['approved']}, cancelled {c['cancelled']}, wrong {c['wrong']}, other {c['other']}"
              + (f" (approved with doubt: {c['approved with doubt']})" if c["approved with doubt"] else ""))
    for name, (secs, n) in slow_parts(rows).items():
        print(f"  {name}: median {secs:.1f} s ({n} steps)")
