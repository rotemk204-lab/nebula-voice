"""The icon shows the right phase, most urgent first; every phase draws fast enough; the inner ring
turns light over a dark screen and dark over a light one (it must not see itself)."""
import time
import tkinter as tk
import window

def check(setup, want):
    window.state.update(asking=False, busy=False)
    window.voice.update(proc=None, level=None, transcribing=False)
    setup()
    assert window.phase() == want, (window.phase(), want)

now = time.time
check(lambda: None, "off")
check(lambda: window.voice.update(proc=object()), "listen")
check(lambda: window.voice.update(proc=object(), level={"level": 0.001, "threshold": 0.01, "t": now()}), "listen")
check(lambda: window.voice.update(proc=object(), level={"level": 0.05, "threshold": 0.01, "t": now()}), "hear")
check(lambda: window.voice.update(proc=object(), level={"level": 0.05, "threshold": 0.01, "t": now() - 9}), "listen")  # stale
check(lambda: window.voice.update(transcribing=True), "transcribe")
check(lambda: window.state.update(busy=True), "work")
check(lambda: (window.state.update(busy=True, asking=True), window.voice.update(transcribing=True)), "ask")

import orb
anim, t, worst = orb.Anim(), 1000.0, 0.0
for ph in orb.PHASES:
    for _ in range(6):
        t += 0.07
        start = time.perf_counter()
        frame = anim.frame(ph, t, 0.8)
        worst = max(worst, time.perf_counter() - start)
        assert len(frame) == orb.SIZE * orb.SIZE * 4
c = int(orb.C) * orb.SIZE + int(orb.C)
assert frame[c * 4 + 3] > 200, "the planet is drawn in the middle"
assert frame[3] == 0, "the corner stays see-through"
assert worst < 0.07, f"a frame took {worst:.3f} s, longer than the redraw interval"

assert orb.background_is_dark(bytes([10, 10, 10, 255]) * 100)
assert not orb.background_is_dark(bytes([240, 240, 240, 255]) * 100)

import struct
import make_icon
data = make_icon.ico([(s, make_icon.png(s, make_icon.picture(s))) for s in (16, 256)])
assert struct.unpack("<HHH", data[:6]) == (0, 1, 2), "an .ico with two pictures"
first = struct.unpack("<BBBBHHII", data[6:22])
assert first[0] == 16 and data[first[7]:first[7] + 8] == b"\x89PNG\r\n\x1a\n", first
assert open("nebula.ico", "rb").read(4) == b"\0\0\1\0", "nebula.ico is in the repo"

clicks = []
root = orb.make_orb("test-orb", lambda: "work", lambda: clicks.append(1), lambda: None, 300, 300)
for color, dark in (("#000000", True), ("#ffffff", False)):
    under = tk.Toplevel(root)  # our own plain window behind the icon
    under.overrideredirect(True)
    under.configure(bg=color)
    under.geometry("200x200+240+240")
    under.update()
    root.lift()
    root.update()
    time.sleep(0.3)
    root.look_behind()
    assert root.anim.light_ring == dark, (color, root.anim.light_ring)
    import ctypes
    middle = ctypes.string_at(root.seen, orb.SIZE * orb.SIZE * 4)[c * 4:c * 4 + 3]
    assert middle == bytes([0 if dark else 255] * 3), ("the icon saw itself", middle)
    under.destroy()
assert root.winfo_exists() and root.winfo_width() == orb.SIZE, root.winfo_width()
root.destroy()
print(f"ok: phases most-urgent first; slowest frame {worst * 1000:.0f} ms; the ring follows the screen behind it")
