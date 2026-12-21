"""The Nebula window: a small Hebrew page in Edge (app mode) instead of the terminal.

Everything stays on this PC: the page talks only to this script on 127.0.0.1, at an address with a
random secret, so web pages cannot send it requests. Programs already running on this PC as you can
read that address (it is on Edge's command line); they could click for you anyway.

    python window.py        (or double-click do.bat)
"""

import ctypes
import http.server
import json
import os
import queue
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import see_and_plan as sp

TITLE = "Nebula"  # also how see_and_plan leaves this window out of Windows' list
TOKEN = secrets.token_urlsafe(16)
events, answers, lock = [], queue.Queue(), threading.Lock()
state = {"stop": None, "busy": False, "seen": time.time() + 40, "host": ""}  # 40 s for Edge to open


VOICE_PY = r"C:\Work\tools\voice-venv\Scripts\python.exe"  # faster-whisper and NVIDIA libraries live there
VOICE_SCRIPT = Path(__file__).with_name("voice_listen.py")
voice = {"proc": None, "stop": None, "level": None, "transcribing": False}


def tell(event: dict) -> None:
    with lock:
        events.append(event)


def voice_start(sens: int = 6) -> bool:
    """Start recording; the text arrives as a "voice" event. It only goes into the request box."""
    if voice["proc"] is not None:
        return False
    folder = Path(tempfile.mkdtemp(prefix="voice-"))
    voice["stop"] = folder / "stop"
    # Output goes to files, not pipes: with pipes, a recorder started from a worker thread lost its text.
    out, err = open(folder / "out.txt", "wb"), open(folder / "err.txt", "wb")
    voice["proc"] = subprocess.Popen([VOICE_PY, str(VOICE_SCRIPT), str(voice["stop"])], stdout=out, stderr=err,
                                     creationflags=sp.NO_WINDOW, env={**os.environ, "FREEFALL_SENS": str(sens)})
    out.close(), err.close()  # the child keeps its own copies
    threading.Thread(target=voice_finish, args=(voice["proc"], folder), daemon=True).start()
    return True


def voice_finish(proc, folder: Path) -> None:
    told = False
    while proc.poll() is None:  # tell the page when recording ended and the model started, not only at the end
        time.sleep(0.2)
        data = (folder / "out.txt").read_bytes()
        for line in reversed(data.decode("utf-8", "replace").splitlines()):  # the newest level reading, for the meter
            if '"level"' in line:
                try:
                    voice["level"] = {**json.loads(line), "t": time.time()}
                except ValueError:
                    pass
                break
        if not told and b'"status"' in data:
            told = True
            voice["transcribing"] = True
            tell({"kind": "voice_status", "text": "מתמלל..."})
    voice["level"] = None
    voice["transcribing"] = False
    out, err = (folder / "out.txt").read_bytes(), (folder / "err.txt").read_bytes()
    voice["proc"] = None
    # The result is the last line that is a JSON object. Other lines (library warnings) may come before or after it.
    result = None
    for line in reversed(out.decode("utf-8", "replace").splitlines()):
        try:
            found = json.loads(line)
        except ValueError:
            continue
        if isinstance(found, dict) and ("text" in found or "error" in found):
            result = found
            break
    if result is None:
        shown = out.decode("utf-8", "replace").strip()[:120] or f"no output, exit {proc.returncode}"
        result = {"error": f"no result (exit {proc.returncode}): {shown}"}
    shutil.rmtree(folder, ignore_errors=True)  # one folder per recording; do not leave them behind
    if "error" in result:
        tell({"kind": "voice_error", "text": result["error"]})
    else:
        if result.get("text"):
            voice["secs"] = result.get("secs", {})  # goes into the log row of the request it starts
        tell({"kind": "voice", "text": result.get("text", "")})


def voice_stop() -> None:
    if voice["stop"] is not None:
        voice["stop"].touch()  # the recorder sees the file and transcribes


def ask(need: str, verb: str = "click") -> str:
    """Each question has a number; only an answer to that number counts (a reloaded page shows old buttons)."""
    state["asked"] = state.get("asked", 0) + 1
    tell({"kind": "ask", "need": need, "verb": verb, "id": state["asked"]})
    state["asking"] = True  # the icon blinks and the big window comes up until this is answered
    try:
        return wait_answer()
    finally:
        state["asking"] = False


def wait_answer() -> str:
    while True:
        try:
            got_id, answer = answers.get(timeout=0.2)
            if got_id == state["asked"]:
                return answer
        except queue.Empty:
            if state["stop"] is not None and state["stop"].is_set():
                return "cancel"


sp.tell, sp.ask = tell, ask


def work(request: str, mode: str = "ask") -> None:
    stop = threading.Event()
    state["stop"], state["busy"] = stop, True
    folder = Path(tempfile.mkdtemp(prefix="see-and-plan-"))
    try:
        tell({"kind": "thinking"})
        sp.SECS.clear()
        sp.SECS.update(voice.pop("secs", {}))
        finder = os.environ.get("FREEFALL_FINDER", "")  # do.bat sets "haiku"
        planner = os.environ.get("FREEFALL_PLANNER", "")  # do.bat sets "haiku": sends screenshots out
        sp.loop(type("Args", (), {"request": request, "model": sp.LOCAL_MODEL, "finder": finder,
                                  "planner": planner, "mode": mode})(), folder, stop)
    except SystemExit as e:
        tell({"kind": "error", "text": str(e)})
    except Exception as e:  # shown in the window; there is no terminal to print to
        tell({"kind": "error", "text": f"{type(e).__name__}: {e}"})
    finally:
        sp.RECENT.append(request[:120])  # context for the next, possibly clipped, spoken request
        del sp.RECENT[:-5]
        stop.set()
        sp.delete(folder)
        state["busy"] = False
        tell({"kind": "idle"})


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def route(self):
        """The part after the secret, or None for any request without it or for another host name."""
        prefix = f"/{TOKEN}/"
        if self.headers.get("Host") != state["host"] or not self.path.startswith(prefix):
            return None
        state["seen"] = time.time()
        return self.path[len(prefix):]

    def reply(self, code: int, body: str, kind: str = "application/json") -> None:
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        route = self.route()
        if route == "":
            return self.reply(200, PAGE, "text/html")
        if route == "level":  # the microphone level while recording, for the meter in the window
            level = voice["level"]
            fresh = level is not None and time.time() - level["t"] < 1.5
            return self.reply(200, json.dumps(level if fresh else {}))
        if route is not None and route.startswith("events"):
            since = route.partition("since=")[2]
            since = int(since) if since.isdigit() else 0
            with lock:
                new = events[since:]
            return self.reply(200, json.dumps({"events": new, "next": since + len(new), "busy": state["busy"]},
                                              ensure_ascii=False))
        self.reply(404, "{}")

    def do_POST(self):
        route = self.route()
        if route is None or self.headers.get("Content-Type") != "application/json":
            return self.reply(404, "{}")
        try:
            data = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 10000)) or b"{}")
            if not isinstance(data, dict):
                raise ValueError
        except ValueError:
            return self.reply(400, "{}")
        if route == "run":
            request = str(data.get("request", "")).strip()[:500]
            if state["busy"] or not request:
                return self.reply(409, "{}")
            mode = "bypass" if data.get("mode") == "bypass" else "ask"  # anything else keeps the safe default
            threading.Thread(target=work, args=(request, mode), daemon=True).start()
        elif route == "answer":
            answers.put((data.get("id"), str(data.get("answer", ""))))
        elif route == "stop":
            if state["stop"] is not None:
                state["stop"].set()
        elif route == "voice/start":
            sens = data.get("sens")
            if not voice_start(min(10, max(1, sens)) if isinstance(sens, int) else 6):
                return self.reply(409, "{}")
        elif route == "voice/stop":
            voice_stop()
        else:
            return self.reply(404, "{}")
        self.reply(200, "{}")


def phase() -> str:
    """What the icon shows, most urgent first."""
    if state.get("asking"):
        return "ask"
    if voice["transcribing"]:
        return "transcribe"
    if state["busy"]:
        return "work"
    level = voice["level"]
    if level is not None and time.time() - level["t"] < 1.5:
        return "hear" if level["level"] > level["threshold"] else "listen"
    return "listen" if voice["proc"] is not None else "off"


def find_window():
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = wintypes.HWND
    return user32.FindWindowW("Chrome_WidgetWin_1", TITLE)  # not the icon, which has the same title


def show_big(show: bool, activate: bool = True) -> None:
    """Show the big window on the right side, above other windows (without taking focus unless asked), or minimize it."""
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    user32.SetProcessDPIAware()
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
    hwnd = find_window()
    if not hwnd:
        return
    if not show:
        user32.ShowWindow(hwnd, 6)  # minimize
        return
    user32.ShowWindow(hwnd, 9 if activate else 4)  # restore / show without activating
    width, height = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    w, h = min(520, width // 3), min(760, height - 200)
    # -1: always on top (without the argtypes above it reaches 64-bit Windows as an invalid handle)
    user32.SetWindowPos(hwnd, wintypes.HWND(-1), width - w - 20, 120, w, h, 0 if activate else 0x10)  # 0x10: do not activate


def big_is_shown() -> bool:
    hwnd = find_window()
    return bool(hwnd) and not ctypes.windll.user32.IsIconic(hwnd)


def tuck_away() -> None:
    """The icon is the face of the tool: minimize the big window the moment it exists (it starts off screen)."""
    if os.environ.get("FREEFALL_BIG") == "1":
        return
    for _ in range(300):
        if find_window():
            show_big(False)
            return
        time.sleep(0.05)


def main() -> None:
    import orb
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state["host"] = f"127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://{state['host']}/{TOKEN}/"
    # Its own Edge profile and no background throttling: a tucked-away page must keep listening for minutes and hours.
    profile = Path(tempfile.gettempdir()) / "freefall-edge-profile"
    subprocess.Popen(["cmd", "/c", "start", "", "msedge", f"--app={url}", "--window-size=520,760", "--window-position=-3000,-3000", "--no-first-run",
                      f"--user-data-dir={profile}", "--disable-background-timer-throttling",
                      "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows"],
                     creationflags=sp.NO_WINDOW)
    threading.Thread(target=tuck_away, daemon=True).start()
    ctypes.windll.user32.SetProcessDPIAware()
    width = ctypes.windll.user32.GetSystemMetrics(0)
    done = threading.Event()

    def toggle():
        show_big(not big_is_shown())

    def loudness():  # 0 at the threshold, 1 at twice the threshold
        level = voice["level"]
        if level is None or time.time() - level["t"] >= 1.5:
            return 0.0
        return min(1.0, max(0.0, level["level"] / max(level["threshold"], 1e-6) - 1))

    # top right, below the title bars (where the close buttons are) and above the big window; drag it anywhere
    root = orb.make_orb(TITLE, phase, toggle, done.set, width - 100, 40, loudness)
    shown_for = {"id": 0}

    def log_error(*exc):  # pythonw has no terminal: a failing click handler would vanish without a trace
        import traceback
        with open(Path(__file__).with_name("runs") / "window-errors.txt", "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + "".join(traceback.format_exception(*exc)) + "\n")

    root.report_callback_exception = log_error

    def watch():
        if state.get("asking") and shown_for["id"] != state["asked"]:
            shown_for["id"] = state["asked"]
            show_big(True, activate=False)  # the question must be seen; the app being worked on keeps focus
        gone = False
        if find_window():
            shown_for["edge"], shown_for["missing"] = True, 0
        else:
            shown_for["missing"] = shown_for.get("missing", 0) + 1
            # The page may be slowed down while the window is tucked away, so silence alone does not mean it was
            # closed. A window that existed and is gone (4 checks in a row) does; so does one that never opened.
            gone = shown_for["missing"] > 4 and (shown_for.get("edge") or time.time() - state["seen"] > 15)
        if done.is_set() or gone:
            root.destroy()
            return
        root.after(80, watch)

    root.after(80, watch)
    root.mainloop()
    if state["stop"] is not None:
        state["stop"].set()
    show_big(True)  # leave no minimized window behind, then close it politely
    hwnd = find_window()
    if hwnd:
        ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    server.shutdown()


PAGE = """<!doctype html>
<html lang="he" dir="rtl">
<head>
<meta charset="utf-8">
<title>Nebula</title>
<style>
  body { font-family: "Segoe UI", Arial, sans-serif; margin: 0; padding: 14px; background: #f6f6f7; color: #1c1c1f; font-size: 16px; }
  label { font-weight: 600; }
  textarea { width: 100%; box-sizing: border-box; font: inherit; padding: 8px; margin-top: 6px; border: 1px solid #b9b9bf; border-radius: 6px; resize: vertical; }
  button { font: inherit; padding: 8px 16px; border-radius: 6px; border: 1px solid #8a8a92; background: #fff; cursor: pointer; }
  button:disabled { opacity: .5; cursor: default; }
  button:focus-visible { outline: 3px solid #1a5fd0; outline-offset: 2px; }
  .go { background: #1a5fd0; color: #fff; border-color: #1a5fd0; }
  .warn { background: #b34700; color: #fff; border-color: #b34700; }
  .danger { background: #b71c1c; color: #fff; border-color: #b71c1c; }
  .stop { width: 100%; margin-top: 12px; background: #b71c1c; color: #fff; border-color: #b71c1c; font-weight: 700; }
  .row { display: flex; gap: 8px; margin-top: 8px; }
  .box { background: #fff; border: 1px solid #dcdce0; border-radius: 8px; padding: 10px 12px; margin-top: 10px; }
  ol { margin: 6px 0 0; padding-inline-start: 22px; }
  li { margin: 3px 0; }
  li.now { font-weight: 700; }
  li.done { color: #75757d; }
  .note { margin: 6px 0; }
  .warning { background: #fff3e0; border: 1px solid #b34700; color: #6b2a00; padding: 8px; border-radius: 6px; margin: 6px 0; }
  .risky { background: #ffebee; border-color: #b71c1c; color: #7f0000; }
  .err { color: #b00020; white-space: pre-wrap; }
  #bar { position: relative; height: 12px; background: #e6e6ea; border-radius: 6px; margin: 6px 0; overflow: hidden; }
  #fill { height: 100%; background: #1a5fd0; width: 0; }
  #mark { position: absolute; top: 0; bottom: 0; width: 2px; background: #b71c1c; }
  .hint { color: #55555c; font-size: 14px; margin-top: 12px; }
</style>
</head>
<body>
<label for="req">מה לעשות?</label>
<textarea id="req" rows="2" placeholder="למשל: מזער את Claude, חכה 3 שניות ופתח אותו שוב"></textarea>
<div class="row"><button class="go" id="go">בצע</button><button id="mic">הקלט</button></div>
<label class="note"><input type="checkbox" id="listen" checked> האזנה רציפה: המיקרופון תמיד פתוח, ואחרי כל בקשה הוא חוזר להקשיב</label>
<label class="note">רגישות המיקרופון (גבוה: שומע גם קול שקט, נמוך: רק קול קרוב וברור): <input type="range" id="sens" min="1" max="10" value="6"></label>
<label class="note">מילת הפעלה, אפשר כמה מופרדות בפסיק. ריק: כל משפט שנשמע רץ (תשלום, קודים, מייל וחשבונות עדיין שואלים): <input id="wake" value="" size="30"></label>
<label class="note"><input type="checkbox" id="auto" checked> הרצה אוטומטית אחרי הדיבור: ההקלטה נעצרת בשקט והבקשה רצה בלי ללחוץ "בצע"</label>
<label class="note"><input type="checkbox" id="bypass" checked> בייפס: בלי שאלות, חוץ מתשלום, קודים, מייל וחשבונות (סיסמאות לא מוקלדות אף פעם)</label>
<div class="box" id="meterbox"><b>מד קול</b> <span id="meterstate">המיקרופון כבוי</span>
<div id="bar"><div id="fill"></div><div id="mark"></div></div><div id="meternum" class="hint"></div></div>
<div class="box"><b>כיול</b>
<p class="note">הכלי אומר לך מתי להיות בשקט (5 שניות, הטלוויזיה כמו שהיא) ומתי לדבר (5 שניות), ואז קובע את הרגישות לבד.</p>
<div class="row"><button class="go" id="cal-go">התחל כיול מודרך</button></div>
<p id="calnum" class="note"></p></div>
<div class="box" id="planbox" hidden><b>התוכנית</b><ol id="steps"></ol></div>
<div class="box" id="now" hidden aria-live="polite"></div>
<div id="log" aria-live="polite"></div>
<button class="stop" id="stop" hidden>עצור</button>
<p class="hint">גם <bdi>Esc</bdi> פעמיים, בכל חלון, עוצר. הצילום נשאר במחשב.</p>
<script>
const base = location.pathname;
const $ = id => document.getElementById(id);
let next = 0, current = 0;

function post(route, body) {
  return fetch(base + route, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body || {})});
}
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
function iso(text) { const b = el("bdi", "", text); b.dir = "auto"; return b; }
function note(text, cls) { $("log").appendChild(el("p", "note " + (cls || ""), text)); }
function markSteps() {
  [...$("steps").children].forEach((li, i) => {
    li.className = i + 1 < current ? "done" : i + 1 === current ? "now" : "";
  });
}

const NOTES = {
  clicked: "נלחץ.",
  cancelled: "בוטל. שום דבר לא נלחץ ולא הוקלד.",
  changed: "המסך השתנה: הכפתור כבר לא מתחת לטבעת. לא נלחץ.",
  not_click: "סוג הצעד הזה לא נתמך. עצרתי כאן.",
  not_found: "לא מצאתי איפה ללחוץ על המסך. עצרתי.",
  done: "כל הצעדים בוצעו.",
  esc: "עוצר (נלחץ Esc פעמיים).",
  sent: "התכנון נשלח ל-Anthropic: צילום מסך מלא של המסך הזה.",
};
const REFUSED = {
  secret: "אני אף פעם לא מקליד סיסמאות או סודות.",
  empty: "אין מה להקליד.",
  long: "הטקסט ארוך מ-300 תווים.",
  control: "בטקסט יש ירידת שורה או תו בקרה.",
  key: "המקש הזה לא ברשימה המותרת.",
  shell: "זה חלון טרמינל: טקסט שמוקלד שם מורץ כפקודה.",
  self: "זה החלון של הכלי עצמו. קודם ללחוץ על השדה.",
  password: "זה שדה סיסמה.",
  nofield: "אין שדה טקסט במוקד. קודם ללחוץ על השדה.",
  front: "לא הצלחתי לחזור לחלון הזה.",
  moved: "המוקד עבר למקום אחר.",
};
const VERBS = {
  task: ["בצע את התוכנית", "בצע בכל זאת", "כן, בצע", "זו פעולה מסוכנת. לבצע?"],
  click: ["לחץ", "לחץ בכל זאת", "כן, לחץ", "זו פעולה מסוכנת. ללחוץ?"],
  type: ["הקלד", "הקלד בכל זאת", "כן, הקלד", "זו פעולה מסוכנת. להקליד?"],
  key: ["לחץ מקש", "לחץ מקש בכל זאת", "כן, לחץ מקש", "זו פעולה מסוכנת. ללחוץ על המקש?"],
};

function show(e) {
  const now = $("now");
  if (e.kind === "thinking") {
    running = true;
    $("log").replaceChildren(); $("steps").replaceChildren(); $("planbox").hidden = true;
    now.hidden = false; now.replaceChildren(el("span", "", "מסתכל על המסך ומתכנן..."));
    $("stop").hidden = false; $("go").disabled = true;
  } else if (e.kind === "plan") {
    $("steps").replaceChildren(...e.steps.map(t => { const li = el("li"); li.appendChild(iso(t)); return li; }));
    $("planbox").hidden = false; now.replaceChildren(el("span", "", "מתחיל..."));
  } else if (e.kind === "step") {
    current = e.n; markSteps();
    now.replaceChildren(el("b", "", "צעד " + e.n + ": "), iso(e.text));
    if (e.seconds !== undefined) now.appendChild(el("span", "", " (מחכה " + e.seconds + " שניות)"));
    else now.appendChild(el("p", "note", "מחפש איפה ללחוץ..."));
  } else if (e.kind === "ring") {
    now.querySelectorAll("p").forEach(p => p.remove());
    if (e.name !== null) {
      const p = el("p", "note", "ילחץ על: "); p.appendChild(iso(e.name)); p.appendChild(el("span", "", " (מהרשימה של Windows)"));
      now.appendChild(p);
      if (e.doubt) now.appendChild(el("p", "warning", "שים לב: השם לא מתאים לצעד. בדוק את הטבעת האדומה."));
    } else {
      now.appendChild(el("p", "warning", "שים לב: זה ניחוש לפי התמונה, לא מהרשימה של Windows. הוא טועה לעתים קרובות."));
    }
    if (e.risky) now.appendChild(el("p", "warning risky", "פעולה רגישה: תשלום, קוד או סיסמה, מייל או הודעה, או חשבון."));
    now.appendChild(el("p", "note", "הטבעת האדומה על המסך מראה איפה ילחץ."));
  } else if (e.kind === "typing") {
    now.querySelectorAll("p").forEach(p => p.remove());
    const p = el("p", "note", e.mode === "key" ? "ילחץ על המקש: " : "יקליד: ");
    p.appendChild(iso(e.value)); now.appendChild(p);
    const q = el("p", "note", "בשדה: "); q.appendChild(iso(e.field));
    q.appendChild(el("span", "", " (חלון: ")); q.appendChild(iso(e.title)); q.appendChild(el("span", "", ")"));
    now.appendChild(q);
    if (e.risky) now.appendChild(el("p", "warning risky", "פעולה רגישה: תשלום, קוד או סיסמה, מייל או הודעה, או חשבון."));
    now.appendChild(el("p", "note", "הטבעת האדומה על המסך היא השדה שבו יכתוב."));
  } else if (e.kind === "typed") {
    note(e.mode === "key" ? "המקש נלחץ." : "הוקלדו " + e.n + " תווים.");
  } else if (e.kind === "refused") {
    note("סירבתי: " + (REFUSED[e.why] || e.why) + " שום דבר לא הוקלד.", "err");
  } else if (e.kind === "ask") {
    const row = el("div", "row");
    const v = VERBS[e.verb] || VERBS.click;
    const yes = e.need === "" ? el("button", "go", v[0]) : e.need === "y" ? el("button", "warn", v[1]) : el("button", "danger", v[2]);
    const no = el("button", "", "בטל");
    const bad = el("button", "", "טעות");  // cancels, and the training log notes the choice was wrong
    bad.title = "הבחירה של הכלי שגויה: מבטל ורושם ביומן";
    const answer = a => { row.remove(); post("answer", {answer: a, id: e.id}); };
    yes.onclick = () => { if (e.need !== "yes" || confirm(v[3])) answer(e.need); };
    no.onclick = () => answer("cancel");
    bad.onclick = () => answer("wrong");
    row.append(yes, no, bad); now.appendChild(row); yes.focus();
  } else if (e.kind === "voice") {
    // Text only goes into the request box. Nothing runs until the user presses בצע (or auto-run is ticked).
    setMic(false);
    if (calib.active) { startMic(true); return; }  // measuring: keep the microphone open, ignore the text
    if (calib.ignore) { calib.ignore--; listenAgain(300); return; }
    let said = e.text;
    if (!said) peak = -90;
    if (said && $("listen").checked) {  // an open microphone hears everything: only a sentence that starts with the wake word counts
      const cmd = stripWake(said);
      if (cmd === null) note("שמעתי, בלי מילת הפעלה, לא רץ: " + said);
      else if (cmd === "") note("שמעתי את מילת ההפעלה. מה לעשות?");
      if (!cmd) { listenAgain(300); return; }
      said = cmd;
    }
    if (said) {
      const box = $("req"), auto = $("auto").checked;
      box.value = auto || !box.value ? said : box.value + " " + said;  // a run starts from this sentence only
      box.focus();
      note("שמעתי: " + said + " (שיא הקול שלך: " + Math.round(peak) + " dB)");
    }
    if (said && $("auto").checked) { note("מריץ..."); running = true; $("go").click(); }
    else if (said) note("הטקסט הוכנס לתיבה. לחץ בצע כדי להריץ.");
    else if (!$("listen").checked) note("לא זוהה דיבור.");
    listenAgain(300);
  } else if (e.kind === "voice_status") {
    note(e.text);
  } else if (e.kind === "voice_error") {
    setMic(false); $("listen").checked = false;
    note("ההקלטה נכשלה: " + e.text, "err");
  } else if (e.kind === "error") {
    note(e.text, "err");
  } else if (e.kind === "idle") {
    now.querySelectorAll(".row").forEach(r => r.remove());
    $("stop").hidden = true; $("go").disabled = false;
    running = false; listenAgain(500);
    if (current) markSteps();
  } else if (NOTES[e.kind]) {
    if (e.kind === "done") { current = $("steps").children.length + 1; markSteps(); }
    note(NOTES[e.kind]);
  }
}

async function poll() {
  try {
    const r = await fetch(base + "events?since=" + next);
    const d = await r.json();
    d.events.forEach(show); next = d.next;
  } catch (err) { /* the script is gone or busy; try again */ }
  setTimeout(poll, 300);
}

$("go").onclick = () => {
  const text = $("req").value.trim();
  if (!text) { $("req").focus(); return; }
  current = 0; post("run", {request: text, mode: $("bypass").checked ? "bypass" : "ask"});
};
$("req").addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("go").click(); } });
$("stop").onclick = () => post("stop");
let recording = false;
function setMic(on) {
  recording = on;
  $("mic").textContent = on ? "עצור הקלטה" : "הקלט";
  $("mic").className = on ? "warn" : "";
}
// The text after the wake word, "" if only the wake word was said, null if it is not there. A TV before the
// command in the same sentence does not matter; the wake word only has to be a word of its own.
function stripWake(text) {
  const words = $("wake").value.split(",").map(s => s.trim().toLowerCase()).filter(Boolean);
  if (!words.length) return text;
  const punct = " .,!?:;()-'";
  const isLetter = c => /[א-תa-z]/i.test(c);
  const low = text.toLowerCase();
  let best = null;  // the earliest wake word wins
  for (const w of words) {
    for (let k = low.indexOf(w); k >= 0; k = low.indexOf(w, k + 1)) {
      const rest = text.slice(k + w.length);
      if ((k === 0 || !isLetter(text[k - 1])) && (!rest || !isLetter(rest[0]))) {
        if (best === null || k < best.k) best = {k, rest};
        break;
      }
    }
  }
  if (best === null) return null;
  let j = 0;
  while (j < best.rest.length && punct.includes(best.rest[j])) j++;
  return best.rest.slice(j);
}
let peak = -90;  // the loudest reading since this recording began
let shown = -90;
const toDb = x => (x > 0 ? 20 * Math.log10(x) : -90);
async function pollLevel() {
  try {
    const d = await (await fetch(base + "level")).json();
    if (d.level !== undefined) {
      const raw = toDb(d.level), th = toDb(d.threshold);
      shown = Math.max(raw, shown - 3);  // hold the peak, fall 3 dB per reading: the bar does not jump
      const now = shown;
      peak = Math.max(peak, now);
      const pct = db => Math.max(0, Math.min(100, (db + 70) / 70 * 100));
      if (calib.active) calib.samples.push(raw);
      $("fill").style.width = pct(now) + "%"; $("mark").style.right = (100 - pct(th)) + "%";
      const loud = now > th;
      $("meterstate").textContent = loud ? "שומע קול (מעל הסף)" : "שקט (מתחת לסף)";
      $("meterstate").style.color = loud ? "#1b7f3b" : "#55555c";
      $("meternum").textContent = "עכשיו " + Math.round(now) + " dB · סף " + Math.round(th) + " dB";
    } else {
      $("fill").style.width = "0"; $("meternum").textContent = ""; $("meterstate").textContent = recording ? "מחכה לקול..." : "המיקרופון כבוי";
      $("meterstate").style.color = "";
    }
  } catch (err) { /* the script is busy; try again */ }
  setTimeout(pollLevel, 250);
}
const calib = {active: false, samples: [], ignore: 0, noise: null, voice: null};
const percentile = (list, p) => { const s = [...list].sort((a, b) => a - b); return s[Math.min(s.length - 1, Math.floor(p * s.length))]; };
async function measure(kind) {
  if (calib.active) return;
  const wasListening = $("listen").checked;
  $("listen").checked = false;  // while measuring, nothing it hears is a request
  calib.active = true; calib.samples = [];
  $("cal-go").disabled = true;
  if (!recording) await startMic(true);
  for (let s = 5; s > 0; s--) {
    $("calnum").textContent = (kind === "noise" ? "שקט עכשיו. אל תדבר, הטלוויזיה כמו שהיא. " : "דבר עכשיו, כרגיל. ") + s;
    await new Promise(r => setTimeout(r, 1000));
  }
  calib.active = false;
  calib.ignore = 1;  // the recording ends now; what it heard is not a request
  if (recording) post("voice/stop");
  $("listen").checked = wasListening;
  $("cal-go").disabled = false;
  if (calib.samples.length < 5) { $("calnum").textContent = "לא התקבלו קריאות מהמיקרופון. נסה שוב."; return; }
  calib[kind] = percentile(calib.samples, 0.95);  // 95%: one click does not count
  const out = [];
  if (calib.noise !== null) out.push("רעש הרקע: " + Math.round(calib.noise) + " dB");
  if (calib.voice !== null) out.push("הקול שלך: " + Math.round(calib.voice) + " dB");
  if (calib.noise !== null && calib.voice !== null) {
    const gap = calib.voice - calib.noise, mid = (calib.voice + calib.noise) / 2;
    const sens = Math.min(10, Math.max(1, Math.round(10 - Math.log(10 ** (mid / 20) / 0.004) / Math.log(1.25))));
    $("sens").value = sens;
    out.push("הפרש: " + Math.round(gap) + " dB");
    out.push(gap >= 8 ? "יש הפרדה ברורה. הרגישות הוגדרה ל-" + sens + "." : "הקול שלך קרוב לרעש. מיקרופון קרוב יותר יעזור יותר מכל הגדרה. הרגישות הוגדרה ל-" + sens + " בכל זאת.");
  }
  $("calnum").textContent = out.join(" · ");
}
async function guided() {
  calib.noise = calib.voice = null;
  await measure("noise");
  if (calib.noise === null) return;
  $("calnum").textContent = "מצוין. עוד רגע תתחיל לדבר...";
  await new Promise(r => setTimeout(r, 2000));
  await measure("voice");
}
$("cal-go").onclick = guided;
let running = false;  // a task is running: the continuous listener waits until it ends
async function startMic(quiet) {
  if (recording) return;
  const r = await post("voice/start", {sens: Number($("sens").value)});
  if (r.ok) { peak = -90; setMic(true); if (!quiet) note("מקליט... דבר, ואעצור כשתשתוק."); } else if (!quiet) note("ההקלטה כבר רצה.", "err");
}
function listenAgain(ms) { if ($("listen").checked && !running && !recording) setTimeout(() => startMic(true), ms); }
$("mic").onclick = () => { if (recording) post("voice/stop"); else startMic(false); };  // the result arrives as a voice event
$("listen").onchange = () => {
  if ($("listen").checked) { note("מקשיב. דבר מתי שתרצה."); startMic(true); }
  else { if (recording) post("voice/stop"); note("ההאזנה הרציפה כבויה."); }
};
$("req").focus();
poll();
pollLevel();
if ($("listen").checked) { note("מקשיב. אמור סני ואז מה לעשות."); startMic(true); }  // on by default: no click needed
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
