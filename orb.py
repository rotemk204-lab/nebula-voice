"""The small round icon: a violet planet inside two gyroscope rings, with a moon riding the outer ring.

It is drawn pixel by pixel with real transparency (a layered window), so only the planet and rings show.
The motion tells what Nebula is doing (window.py gives the phase through get_phase()):
  off         rings still, the whole icon faded
  listen      rings sway slowly, the moon circles (faster near one side, like a real orbit)
  hear        the rings turn to face you and thicken with your voice, the moon stops on top
  transcribe  facing you, the inner ring turns slowly
  work        the rings spin in opposite directions, the moon races
  ask         the planet bounces and the rings wobble, again every few seconds, with a soft glow
The inner ring is dark on a light screen and light on a dark one: the icon samples what is behind it.
It stays above other windows, can be dragged, a click shows or hides the big window, a right click offers to close.
"""

import ctypes
import math
import time
import tkinter as tk
from ctypes import wintypes

SIZE = 72  # window size in pixels; the drawing is laid out on a 100 x 100 grid and scaled
K = SIZE / 100
C = (SIZE - 1) / 2
PLANET, PLANET_SHADOW, PLANET_LIGHT = (91, 63, 148), (35, 22, 64), (211, 184, 242)  # the "nebula" colors
RING, MOON = (199, 125, 186), (243, 233, 247)
INNER_DARK, INNER_LIGHT = (20, 24, 46), (242, 244, 250)
# phase: (outer ring speed, inner ring speed, moon speed, how much the rings face you 0..1)
PHASES = {
    "off": (0.0, 0.0, 0.0, 0.3),
    "listen": (0.22, -0.35, 0.9, 0.3),
    "hear": (0.0, 0.0, 0.0, 1.0),
    "transcribe": (0.0, -1.0, 0.0, 1.0),
    "work": (2.4, -3.4, 3.6, 0.1),
    "ask": (0.0, 0.0, 0.5, 0.3),
}

user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
H, DC, P = wintypes.HWND, wintypes.HDC, ctypes.c_void_p
I = ctypes.c_int
for fn, args in [
    (user32.UpdateLayeredWindow, [H, DC, P, P, DC, P, wintypes.COLORREF, P, wintypes.DWORD]),
    (user32.GetDC, [H]), (user32.GetWindowLongW, [H, I]), (user32.SetWindowLongW, [H, I, ctypes.c_long]),
    (user32.GetParent, [H]), (gdi32.CreateCompatibleDC, [DC]), (gdi32.SelectObject, [DC, wintypes.HGDIOBJ]),
    (gdi32.CreateDIBSection, [DC, P, wintypes.UINT, P, wintypes.HANDLE, wintypes.DWORD]),
    (gdi32.BitBlt, [DC, I, I, I, I, DC, I, I, wintypes.DWORD]), (user32.SetWindowDisplayAffinity, [H, wintypes.DWORD]),
]:
    fn.argtypes = args
user32.GetParent.restype = wintypes.HWND
user32.GetDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.CreateDIBSection.restype = wintypes.HANDLE


class _Header(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("w", wintypes.LONG), ("h", wintypes.LONG), ("planes", wintypes.WORD),
                ("bits", wintypes.WORD), ("compression", wintypes.DWORD), ("image", wintypes.DWORD), ("x", wintypes.LONG),
                ("y", wintypes.LONG), ("used", wintypes.DWORD), ("important", wintypes.DWORD)]


class _Blend(ctypes.Structure):
    _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("alpha", ctypes.c_ubyte), ("fmt", ctypes.c_ubyte)]


class _Size(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


class _Point(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _Spring:
    """A value that follows its target with a little overshoot, so moves start and settle softly."""

    def __init__(self, v, k=55.0, c=9.0):
        self.p, self.v, self.t, self.k, self.c = v, 0.0, v, k, c

    def step(self, dt):
        self.v += (self.k * (self.t - self.p) - self.c * self.v) * dt
        self.p += self.v * dt


def _mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


class Anim:
    """Keeps the motion between frames; frame() returns one picture as premultiplied BGRA bytes."""

    def __init__(self, size=SIZE):
        self.size = size  # the live icon uses SIZE; make_icon.py draws larger still pictures
        self.phase, self.last = "off", None
        self.ao = self.ai = 0.0
        self.mu = -math.pi / 2
        self.open, self.squash, self.wobble = _Spring(0.3), _Spring(0.0, 220, 11), _Spring(0.0, 140, 4)
        self.voice, self.invert = _Spring(0.0, 90, 14), _Spring(0.0, 30, 10)
        self.next_nudge = 0.0
        self.light_ring = False  # True on a dark screen

    def frame(self, phase, now, level=0.0):
        dt = 0.07 if self.last is None else min(0.1, now - self.last)
        self.last = now
        if phase not in PHASES:
            phase = "off"
        if phase != self.phase:
            self.phase = phase
            self.squash.v -= 3 if phase == "ask" else 1.5
            if phase == "ask":
                self.wobble.v += 6
                self.next_nudge = now + 2.5
        if phase == "ask" and now >= self.next_nudge:  # keep drawing the eye until answered
            self.squash.v -= 3
            self.wobble.v += 6
            self.next_nudge = now + 2.5
        so, si, sm, face = PHASES[phase]
        self.open.t = face
        self.voice.t = level if phase == "hear" else 0.0
        self.invert.t = 1.0 if self.light_ring else 0.0
        for s in (self.open, self.squash, self.wobble, self.voice, self.invert):
            s.step(dt)
        self.ao += dt * so
        self.ai += dt * si
        if phase in ("hear", "transcribe"):  # park the moon on top
            m = self.mu % (2 * math.pi)
            self.mu += (3 * math.pi / 2 - m) * min(1.0, dt * 3)
        else:
            self.mu += dt * sm * (1 + 0.55 * math.cos(self.mu))  # faster on one side, like a real orbit
        return self._draw(now)

    def _draw(self, now):
        SIZE, K = self.size, self.size / 100  # noqa: N806 (shadow the module values for this picture's size)
        C = (SIZE - 1) / 2  # noqa: N806

        def _px(x, y):
            return C + (x - 50) * K, C + (y - 50) * K

        v, op, w = max(0.0, self.voice.p), self.open.p, self.wobble.p * 0.12
        fo = max(0.14, (0.32 + 0.2 * math.sin(self.ao * 1.3)) * (1 - op) + op)
        fi = max(0.14, (0.5 + 0.35 * math.cos(self.ai * 1.1)) * (1 - op) + op)
        ro, ri = -0.42 + self.ao * 0.35 + w * 0.7, 0.5 + self.ai * 0.5 - w * 0.9
        r_out, r_in = 33 * (1 + v * 0.04), 23 * (1 + v * 0.12)
        inner = _mix(INNER_DARK, INNER_LIGHT, min(1.0, max(0.0, self.invert.p)))
        n = SIZE * SIZE
        buf = [[0.0, 0.0, 0.0, 0.0] for _ in range(n)]  # premultiplied r, g, b, a

        def over(cov, color, alpha=1.0):
            r, g, b = color
            for i, a in cov.items():
                a *= alpha
                px = buf[i]
                k = 1 - a
                px[0], px[1], px[2], px[3] = r * a + px[0] * k, g * a + px[1] * k, b * a + px[2] * k, a + px[3] * k

        def ring(radius, flat, rot, a0, width):
            cov, half = {}, width * K / 2
            steps = max(24, int(radius * K * math.pi * 2.2))
            cr, sr = math.cos(rot), math.sin(rot)
            for j in range(steps + 1):
                u = a0 + math.pi * j / steps
                x, y = radius * math.cos(u), radius * flat * math.sin(u)
                fx, fy = _px(50 + x * cr - y * sr, 50 + x * sr + y * cr)
                for py in range(int(fy - half - 1), int(fy + half + 2)):
                    for qx in range(int(fx - half - 1), int(fx + half + 2)):
                        if 0 <= py < SIZE and 0 <= qx < SIZE:
                            a = min(1.0, half + 0.5 - math.hypot(qx - fx, py - fy))
                            i = py * SIZE + qx
                            if a > cov.get(i, 0.0):
                                cov[i] = a
            return cov

        def disc(cx, cy, r):
            cov, (fx, fy), rp = {}, _px(cx, cy), r * K
            for py in range(int(fy - rp - 1), int(fy + rp + 2)):
                for qx in range(int(fx - rp - 1), int(fx + rp + 2)):
                    if 0 <= py < SIZE and 0 <= qx < SIZE:
                        a = min(1.0, rp + 0.5 - math.hypot(qx - fx, py - fy))
                        if a > 0:
                            cov[py * SIZE + qx] = a
            return cov

        glow = 0.0
        if self.phase == "ask":
            glow = 0.35 + 0.25 * math.sin(now * 4)
        elif self.phase == "hear":
            glow = 0.25 * v
        if glow > 0:
            g = {}
            for i in range(n):
                d = math.hypot(i % SIZE - C, i // SIZE - C) / K
                if d < 40:
                    g[i] = glow * math.exp(-((d - 14) / 9) ** 2)
            over(g, RING)

        mx0, my0 = r_out * math.cos(self.mu), r_out * fo * math.sin(self.mu)
        mx, my = 50 + mx0 * math.cos(ro) - my0 * math.sin(ro), 50 + mx0 * math.sin(ro) + my0 * math.cos(ro)
        moon_front = math.sin(self.mu) > 0 or op > 0.9

        back = 0.5 + op * 0.5
        over(ring(r_out, fo, ro, math.pi, 2.6), RING, back)
        over(ring(r_in, fi, ri, math.pi, 1.8), inner, 0.45 + op * 0.55)
        if not moon_front:
            over(disc(mx, my, 4.4), inner, 0.6)
            over(disc(mx, my, 3.6), MOON, 0.6)

        sq = self.squash.p * 0.06  # the planet, squashed a little when it bounces
        sx, sy, rp = 1 - sq, 1 + sq, 15 * K
        cov_p, shade, spot = {}, {}, {}
        for py in range(int(C - rp * 1.3), int(C + rp * 1.3) + 2):
            for qx in range(int(C - rp * 1.3), int(C + rp * 1.3) + 2):
                if not (0 <= py < SIZE and 0 <= qx < SIZE):
                    continue
                ux, uy = (qx - C) / sx, (py - C) / sy
                a = min(1.0, rp + 0.5 - math.hypot(ux, uy))
                if a <= 0:
                    continue
                i = py * SIZE + qx
                cov_p[i] = a
                s = min(1.0, max(0.0, rp + 0.5 - math.hypot(ux - 6 * K, uy - 5 * K)))  # the night side
                if s > 0:
                    shade[i] = s * a * 0.6
                h = min(1.0, max(0.0, 2.6 * K + 0.5 - math.hypot(ux + 5 * K, uy + 6 * K)))  # the lit spot
                if h > 0:
                    spot[i] = h * 0.85
        over(cov_p, PLANET)
        over(shade, PLANET_SHADOW)
        over(spot, PLANET_LIGHT)

        over(ring(r_in, fi, ri, 0, 2.0 + v * 1.4), inner)
        over(ring(r_out, fo, ro, 0, 3.0 + v * 1.8), RING)
        if moon_front:
            over(disc(mx, my, 4.4), inner)
            over(disc(mx, my, 3.6), MOON)

        fade = 0.55 if self.phase == "off" else 1.0
        out = bytearray(n * 4)
        for i, (r, g, b, a) in enumerate(buf):
            if a > 0.002:
                o = i * 4
                out[o], out[o + 1], out[o + 2], out[o + 3] = (int(min(255, b * fade)), int(min(255, g * fade)),
                                                              int(min(255, r * fade)), int(min(255, a * 255 * fade)))
        return bytes(out)


def background_is_dark(pixels: bytes) -> bool:
    """pixels: BGRA of what is behind the icon. Dark means the inner ring should be light."""
    total, count = 0.0, 0
    for o in range(0, len(pixels), 16):  # every 4th pixel is plenty
        b, g, r = pixels[o], pixels[o + 1], pixels[o + 2]
        total += 0.2126 * r + 0.7152 * g + 0.0722 * b
        count += 1
    return count > 0 and total / count / 255 < 0.45


def make_orb(title: str, get_phase, on_click, on_close, x: int, y: int, get_level=lambda: 0.0):
    """Build the icon; the caller runs root.mainloop(). get_phase() returns a key of PHASES,
    get_level() how loud the voice is, 0..1."""
    root = tk.Tk()
    root.title(title)
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.geometry(f"{SIZE}x{SIZE}+{x}+{y}")
    root.update()
    hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
    user32.SetWindowLongW(hwnd, -20, user32.GetWindowLongW(hwnd, -20) | 0x80000 | 0x80)  # layered, tool window
    # left out of screen copies, so look_behind sees the screen and not the icon (Windows 10 2004 and later)
    user32.SetWindowDisplayAffinity(hwnd, 0x11)  # WDA_EXCLUDEFROMCAPTURE

    header = _Header(ctypes.sizeof(_Header), SIZE, -SIZE, 1, 32, 0, 0, 0, 0, 0, 0)  # negative height: top row first
    screen = user32.GetDC(None)
    bits, seen = ctypes.c_void_p(), ctypes.c_void_p()
    memdc, behind = gdi32.CreateCompatibleDC(screen), gdi32.CreateCompatibleDC(screen)
    gdi32.SelectObject(memdc, gdi32.CreateDIBSection(memdc, ctypes.byref(header), 0, ctypes.byref(bits), None, 0))
    gdi32.SelectObject(behind, gdi32.CreateDIBSection(behind, ctypes.byref(header), 0, ctypes.byref(seen), None, 0))
    blend, size, origin = _Blend(0, 0, 255, 1), _Size(SIZE, SIZE), _Point(0, 0)  # AC_SRC_OVER, per-pixel alpha
    anim = Anim()

    def look_behind():
        gdi32.BitBlt(behind, 0, 0, SIZE, SIZE, screen, root.winfo_x(), root.winfo_y(), 0x00CC0020)  # SRCCOPY
        anim.light_ring = background_is_dark(ctypes.string_at(seen, SIZE * SIZE * 4))
        root.after(500, look_behind)

    root.look_behind, root.seen = look_behind, seen  # for the test
    root.anim = anim

    menu = tk.Menu(root, tearoff=0)
    menu.add_command(label="סגור את Nebula", command=on_close)
    drag = {"x": 0, "y": 0, "moved": False, "sx": 0, "sy": 0}

    def press(e):
        drag.update(x=e.x_root - root.winfo_x(), y=e.y_root - root.winfo_y(), moved=False, sx=e.x_root, sy=e.y_root)

    def move(e):
        if abs(e.x_root - drag["sx"]) + abs(e.y_root - drag["sy"]) > 4:
            drag["moved"] = True
        if drag["moved"]:
            root.geometry(f"+{e.x_root - drag['x']}+{e.y_root - drag['y']}")

    def release(_):
        if not drag["moved"]:
            on_click()

    root.bind("<ButtonPress-1>", press)
    root.bind("<B1-Motion>", move)
    root.bind("<ButtonRelease-1>", release)
    root.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))

    def draw():
        ctypes.memmove(bits, anim.frame(get_phase(), time.time(), get_level()), SIZE * SIZE * 4)
        user32.UpdateLayeredWindow(hwnd, screen, None, ctypes.byref(size), memdc, ctypes.byref(origin), 0,
                                   ctypes.byref(blend), 2)  # ULW_ALPHA
        root.after(70, draw)

    look_behind()
    draw()
    return root
