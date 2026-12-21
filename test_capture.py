"""Self-check without a model: capture, the Windows list, marking, the ring and one click.

It moves the mouse once, to click a small test window of its own. Don't touch the mouse for ~6 seconds.

    python test_capture.py
"""

import subprocess
import tempfile
import time
from pathlib import Path

from see_and_plan import by_name, capture, click, elements, mark, only_named_app, parse_json, parse_plan, rank, show_ring, spots, still_there, words

with tempfile.TemporaryDirectory() as d:
    png = Path(d) / "screen.png"
    capture(png)
    data = png.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    assert len(data) > 1000, f"too small: {len(data)} bytes"
    elems = elements()
    assert any(kind == "Button" and name == "Start" for name, kind, _, _ in elems), "Windows did not list the Start button"

    fake = [("A", "Button", (0, 0, 10, 20)), ("B", "Button", (100, 100, 200, 120))]
    steps = [{"text": "click B", "element": 1, "x": -1, "y": -1}, {"text": "type", "element": -1, "x": -1, "y": -1},
             {"text": "bad", "element": 9, "x": 2000, "y": 5}, {"text": "picture", "element": -1, "x": 500, "y": 250}]
    assert spots(steps, fake, (2000, 1000)) == [(1, 150, 110), (4, 1000, 250)], "element center, else picture guess"

    assert "מסחר" in words("פתח את חדר המסחר"), "a Hebrew prefix letter hides the word"

    # The tool's own window (title Nebula) is blacked out in the screenshot.
    own = subprocess.Popen(["powershell", "-NoProfile", "-Command", """
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type -Name Dpi -Namespace W -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[W.Dpi]::SetProcessDPIAware() | Out-Null
$f = New-Object System.Windows.Forms.Form; $f.Text = 'Nebula'; $f.TopMost = $true; $f.StartPosition = 'Manual'
$f.BackColor = [System.Drawing.Color]::White; $f.Bounds = New-Object System.Drawing.Rectangle 300, 300, 300, 200
[System.Windows.Forms.Application]::Run($f)"""])
    time.sleep(3)
    hidden = Path(d) / "hidden.png"
    capture(hidden)
    own.kill()
    dark = subprocess.run(["powershell", "-NoProfile", "-Command",
        f"Add-Type -AssemblyName System.Drawing; $b=[System.Drawing.Bitmap]::FromFile('{hidden}'); $p=$b.GetPixel(450,400); \"$($p.R),$($p.G),$($p.B)\"; $b.Dispose()"],
        capture_output=True, text=True).stdout.strip()
    assert dark == "0,0,0", f"the Nebula window was not blacked out, pixel is {dark}"
    noise = [(f"test window {i}", "ListItem", (0, 0, 1, 1), "w") for i in range(50)]
    ranked = rank(noise + [("Apple", "Button", (0, 0, 1, 1), "w")], "in the test window click Apple")
    assert ranked[0][0] == "Apple", f"the rare word should win over common ones, first is {ranked[0][0]}"
    two = [("Toggle Chat", "Button", (0, 0, 1, 1), "run.bat - Visual Studio Code"),
           ("Code", "RadioButton", (0, 0, 1, 1), "Freefall repository — Claude")]
    assert rank(two, "click Code in Claude")[0][0] == "Code", "the named app's button should come first"
    long = [("Fix the screen check refusing the Claude app's Minimize button Electron apps rep", "TreeItem", (0, 0, 1, 1), "w"),
            ("Code", "RadioButton", (0, 0, 1, 1), "w")]
    assert rank(long, "click the button to return to Claude Code")[0][0] == "Code", "a line of text beat a button"
    apps = [("Toggle Chat", "Button", (0, 0, 1, 1), "run.bat - Visual Studio Code"),
            ("Claude", "RadioButton", (0, 0, 1, 1), "Freefall repository — Claude"),
            ("Claude - 1 running window", "Button", (0, 0, 1, 1), "taskbar")]
    assert [e[0] for e in only_named_app("switch to chat in Claude", apps)] == ["Claude"], "other apps stay listed"
    assert len(only_named_app("click the Claude icon in the taskbar", apps)) == 2, "taskbar step lost the taskbar"
    assert len(only_named_app("click the chat button", apps)) == 3, "no app named: keep everything"
    assert parse_plan('sure: {"steps": [{"text": "a", "action": "click"}]} done') == [{"text": "a", "action": "click"}]
    assert parse_plan("no json here") is None and parse_plan('{"steps": 3}') is None, "a bad reply is refused"
    assert parse_json('pick: {"element": 4, "x": -1, "y": -1}') == {"element": 4, "x": -1, "y": -1}
    assert parse_json("[1]") is None and parse_json("nothing") is None, "only an object counts"
    assert elements()[0][3] == "taskbar", "Windows' list should say each thing's window"
    bar = rank([("Start", "Button", (0, 0, 1, 1), "w"), ("Calculator - 1 running window", "Button", (0, 0, 1, 1), "w"),
                ("Minimize Calculator", "Button", (0, 0, 1, 1), "w")], "click the Calculator icon on the taskbar")
    start = [n for n, _, _, _ in bar].index("Start")
    assert bar[by_name("click the Calculator icon on the taskbar", start, bar)][0].startswith("Calculator"), "wrong pick kept"
    assert by_name("click the Start button", 0, [("Start", "Button", (0, 0, 1, 1), "w")]) == 0, "a right pick was changed"
    noisy = [("Run in background: Running tests, then the Calculator minimize-reopen loop", "Button", (0, 0, 1, 1), "w")] + bar
    pick = by_name("click the Calculator icon in the taskbar", [n for n, _, _, _ in noisy].index("Start"), noisy)
    assert noisy[pick][0] == "Calculator - 1 running window", f"long text beat the button: {noisy[pick][0]}"
    assert by_name("click the minimize button", 1, bar) == 1, "a pick that shares a word was changed"
    assert by_name("click the Calculator window", start, bar) == start, "only taskbar steps are changed"

    marked = Path(d) / "marked.png"
    mark(png, marked, [(1, 200, 200)])  # one point: PowerShell once flattened it and drew at 0,0
    pixel = subprocess.run(["powershell", "-NoProfile", "-Command",
        f"Add-Type -AssemblyName System.Drawing; $b=[System.Drawing.Bitmap]::FromFile('{marked}'); $p=$b.GetPixel(225,200); \"$($p.R),$($p.G),$($p.B)\"; $b.Dispose()"],
        capture_output=True, text=True).stdout.strip()
    assert pixel == "255,0,0", f"no red ring at the point, pixel is {pixel}"

    # The click lands where it should: a test window of our own with one button, clicked at its center.
    ring = show_ring(300, 300)
    time.sleep(2)
    assert ring.poll() is None, "the ring on the screen did not stay up"
    ring.kill()
    ring.wait()
    hit = Path(d) / "clicked.txt"
    form = subprocess.Popen(["powershell", "-NoProfile", "-Command", f"""
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type -Name Dpi -Namespace W -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[W.Dpi]::SetProcessDPIAware() | Out-Null
$f = New-Object System.Windows.Forms.Form; $f.TopMost = $true; $f.FormBorderStyle = 'None'; $f.StartPosition = 'Manual'
$f.Bounds = New-Object System.Drawing.Rectangle 400, 400, 200, 100
$b = New-Object System.Windows.Forms.Button; $b.Dock = 'Fill'; $b.Text = 'freefall test'
$b.Add_Click({{ Set-Content -Path '{hit}' -Value ok; $f.Close() }}); $f.Controls.Add($b)
$f.Add_Shown({{ $f.Activate() }}); [System.Windows.Forms.Application]::Run($f)"""])
    time.sleep(3)
    assert still_there(500, 450, "freefall test"), "Windows does not see the test button under the point"
    click(500, 450)
    try:
        form.wait(timeout=5)
    except subprocess.TimeoutExpired:
        form.kill()
    assert hit.exists(), "the click did not reach the test button"
    assert not still_there(500, 450, "freefall test"), "a closed window still counts as there"
    print(f"OK: PNG {len(data)} bytes, {len(elems)} clickable things from Windows, marking, ring and click work")
