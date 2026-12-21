"""Training log: wrong/cancelled/approved are recorded per step, typed text never is, the summary counts them.
No screen, no clicks, no keyboard (fake model, fake click and typing). Writes only to a temp file."""
import builtins, io, json, sys, tempfile, threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import see_and_plan as sp
import training_log as tl

tmp = Path(tempfile.mkdtemp(prefix="ff-log-"))
sp.LOG = tmp / "runs.jsonl"
clicks, sent = [], []
sp.capture = lambda p: None
sp.png_size = lambda p: (1920, 1080)
sp.elements = lambda r="": [("A", "Button", (0, 0, 20, 20), "w"), ("B", "Button", (100, 100, 120, 120), "w")]
sp.show_ring = lambda x, y: type("R", (), {"kill": lambda s: None, "wait": lambda s: None})()
sp.still_there = lambda x, y, n: True
sp.click = lambda x, y: clicks.append((x, y))
sp.bring_front = lambda h: True
sp.send_units = lambda units, hwnd, stop=None: (sent.append(len(units)), len(units))[1]
sp.focus = lambda: {"hwnd": 1, "proc": "notepad", "title": "Untitled", "name": "Text editor", "type": "Edit",
                    "cls": "edit", "password": False, "rect": (200, 200, 400, 300)}
C = {"text": "a", "action": "click", "seconds": 0, "risky": False}
T = {"text": "type it", "action": "type", "seconds": 0, "risky": False, "value": "SECRET-LOOKING-TEXT"}


def run(answer, steps, finds, mode="ask"):
    answers, got = iter([{"steps": steps}] + finds), []
    sp.esc_watch = lambda *a: threading.Event()
    sp.ollama = lambda *a: next(answers)
    builtins.input = lambda *_: answer
    args = type("A", (), {"request": "do it", "model": "m", "mode": mode})()
    out, sys.stdout = sys.stdout, io.StringIO()
    try:
        sp.loop(args, Path("."))
    finally:
        sys.stdout = out
    return [json.loads(l) for l in sp.LOG.read_text(encoding="utf-8").splitlines()][-1]

# ask mode: one yes for the whole plan, then a plain listed click runs without another question
F = {"element": 0, "x": -1, "y": -1}
row = run("wrong", [C], [F])
assert row["outcome"] == "wrong" and clicks == [], row  # the plan was refused as wrong, nothing ran
row = run("n", [C], [F]);  assert row["outcome"] == "cancelled" and clicks == [], row
row = run("", [C], [F]);   assert row["outcome"].startswith("clicked") and clicks == [(10, 10)], row
assert row["flags"] == {"listed": True, "doubt": False, "risky": False}, row
# bypass: no question at all, the plan runs even if the answer would refuse it
clicks.clear()
row = run("n", [C], [F], "bypass"); assert row["outcome"].startswith("clicked") and clicks == [(10, 10)], row
clicks.clear()
# bypass still asks about a sensitive step: a "no" stops it
S = {"text": "send the email", "action": "click", "seconds": 0, "risky": True}
row = run("n", [S], [F], "bypass"); assert row["outcome"] == "cancelled" and clicks == [], row
row = run("wrong", [T], []); assert row["outcome"] == "wrong" and sent == [], row
row = run("", [T], []);    assert row["outcome"].startswith("typed") and sent, row
assert "SECRET-LOOKING-TEXT" not in sp.LOG.read_text(encoding="utf-8"), "typed text reached the log"

rows = [json.loads(l) for l in sp.LOG.read_text(encoding="utf-8").splitlines()]
s = tl.summary(rows)["m"]
assert s["approved"] == 3 and s["cancelled"] == 2 and s["wrong"] == 2, dict(s)
assert all("total" in r["secs"] for r in rows), "every row says how long the step took"
import time
sp.SECS.clear()
with sp.part("model"): time.sleep(0.05)
with sp.part("model"): time.sleep(0.05)
got = sp.take_secs()
assert 0.09 <= got["model"] < 0.5 and "model" not in sp.SECS, got  # added up, then reset for the next step
assert list(tl.slow_parts([{"secs": {"a": 1, "b": 3}}, {"secs": {"a": 2}}, {}]).items()) == [("b", (3, 1)), ("a", (1.5, 2))]
print("OK: plan approval, bypass, typed text not logged, summary counts them")
