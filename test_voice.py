"""Self-check for the voice input. Records about 3 seconds of whatever the microphone hears (no speech needed)
and checks the path the window uses: start, stop, transcription, and a "voice" event.

    python test_voice.py
"""

import subprocess
import sys
import time

import window

# 1. The recorder refuses to run without its stop-file argument.
r = subprocess.run([window.VOICE_PY, str(window.VOICE_SCRIPT)], capture_output=True, text=True, timeout=60)
assert r.returncode == 2 and '"error"' in r.stdout, (r.returncode, r.stdout, r.stderr[-300:])
print("ok: no argument -> usage error")

# 2. Start, record about 3 seconds, stop, wait for the result event.
assert window.voice_start() is True
assert window.voice_start() is False, "a second start must be refused while recording"
time.sleep(3)
window.voice_stop()
deadline = time.time() + 240
result = None
while time.time() < deadline and result is None:
    with window.lock:
        for e in window.events:
            if e["kind"] in ("voice", "voice_error"):
                result = e
    time.sleep(0.5)
assert result is not None, "no voice event within 240 s"
assert result["kind"] == "voice", result  # a voice_error means the path is broken
assert window.voice["proc"] is None, "the recorder should have exited"
print("ok: recorder exited, text =", repr(result["text"][:80]))

# 3. The page has the button and the handler, and nothing auto-runs the text.
assert 'id="mic"' in window.PAGE and "voice/start" in window.PAGE and "voice/stop" in window.PAGE
assert "לחץ בצע כדי להריץ" in window.PAGE
print("ok: page has the button, routes and the no-auto-run note")
sys.exit(0)
