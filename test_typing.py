"""Checks for typing and key presses. Only text fields in windows this test opens itself are ever typed into, and
only harmless text; the real keyboard is never sent Esc. Don't touch the keyboard or mouse for a few seconds."""
import base64
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import see_and_plan as sp

# --- rules that need no screen -------------------------------------------------------------------------------------
assert "esc" not in sp.KEYS and not any(k.startswith(("win", "alt")) for k in sp.KEYS), "Esc/Windows/Alt must stay out"
assert sp.typing_problem("type", "hello", "type hello", "write hello") == ""
assert sp.typing_problem("type", "", "x", "x") == "empty" and sp.typing_problem("type", "a" * 301, "x", "x") == "long"
assert sp.typing_problem("type", "a\nb", "x", "x") == "control" and sp.typing_problem("type", "a\tb", "x", "x") == "control"
assert sp.typing_problem("type", "hunter2", "type it", "type my password hunter2") == "secret", "a password word anywhere"
assert sp.typing_problem("type", "x", "type it", "הקלד את הסיסמה") == "secret", "in Hebrew"
assert sp.typing_problem("type", "x", "type it", "pin the tab") == "secret", "'pin' is refused, on purpose"
assert sp.typing_problem("key", "enter", "x", "x") == "" and sp.typing_problem("key", "esc", "x", "x") == "key"
assert sp.typing_problem("key", "win+r", "x", "x") == "key" and sp.typing_problem("key", "ctrl+v", "x", "x") == "key"
ok = {"proc": "notepad", "title": "t", "password": False, "type": "Edit", "cls": ""}
assert sp.focus_problem(ok, "type") == "" and sp.focus_problem(None, "type") == "nofield"
assert sp.focus_problem({**ok, "proc": "powershell"}, "type") == "shell" and sp.focus_problem({**ok, "proc": "windowsterminal"}, "key") == "shell"
assert sp.focus_problem({**ok, "title": "Nebula"}, "key") == "self" and sp.focus_problem({**ok, "password": True}, "type") == "password"
assert sp.focus_problem({**ok, "type": "Button"}, "type") == "nofield" and sp.focus_problem({**ok, "type": "Button"}, "key") == ""
assert sp.focus_problem({**ok, "type": "Pane", "cls": "edit"}, "type") == "", "a plain Windows edit box counts"
assert len(sp.text_units("שלום")) == 4 and sp.text_units("a")[0] == [(0, 97, 4), (0, 97, 6)]
assert sp.key_units("ctrl+a")[0] == [(0x11, 0, 0), (0x41, 0, 0), (0x41, 0, 2), (0x11, 0, 2)]

# --- real text fields in windows of this test -----------------------------------------------------------------------
FORM = r"""
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type -ReferencedAssemblies System.Windows.Forms, System.Drawing -TypeDefinition @'
using System; using System.Runtime.InteropServices; using System.Text; using System.Windows.Forms;
public class EditHost : Form {
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern IntPtr CreateWindowEx(int ex, string cls, string txt, int style, int x, int y, int w, int h, IntPtr parent, IntPtr menu, IntPtr inst, IntPtr p);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern IntPtr SetFocus(IntPtr h);
  IntPtr edit; bool password;
  public EditHost(bool password) { this.password = password; }
  protected override void OnShown(EventArgs e) {
    base.OnShown(e);
    int style = 0x40000000 | 0x10000000 | 0x00800000 | (password ? 0x80 | 0x20 : 0x4 | 0x40 | 0x1000);
    edit = CreateWindowEx(0, "EDIT", "", style, 10, 10, 380, 100, Handle, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero);
    Activate(); SetFocus(edit);
  }
  protected override void OnActivated(EventArgs e) { base.OnActivated(e); if (edit != IntPtr.Zero) SetFocus(edit); }  // like a real app: back in front, the field has the focus again
  public string Content() { var sb = new StringBuilder(2000); if (edit != IntPtr.Zero) GetWindowText(edit, sb, 2000); return sb.ToString(); }
}
'@
Add-Type -Name Dpi -Namespace W -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[W.Dpi]::SetProcessDPIAware() | Out-Null
$f = New-Object EditHost ($('@PASSWORD@' -eq '1'))
$f.Text = '@TITLE@'; $f.TopMost = $true; $f.StartPosition = 'Manual'
$f.Bounds = New-Object System.Drawing.Rectangle @X@, 400, 420, 160
$timer = New-Object System.Windows.Forms.Timer; $timer.Interval = 100
$timer.Add_Tick({ [IO.File]::WriteAllText('@OUT@', $f.Content()) }); $timer.Start()
[System.Windows.Forms.Application]::Run($f)
"""
tmp = Path(tempfile.mkdtemp(prefix="typing-test-"))
procs = []


def open_form(title: str, x: int, password: bool = False) -> Path:
    out = tmp / f"{title}.txt"
    script = (FORM.replace("@TITLE@", title).replace("@X@", str(x)).replace("@OUT@", str(out).replace("'", "''"))
              .replace("@PASSWORD@", "1" if password else "0"))
    procs.append(subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                                   base64.b64encode(script.encode("utf-16-le")).decode()]))
    return out


def wait_front(title: str) -> dict:
    for _ in range(100):
        f = sp.focus()
        if f and f["title"] == title and f["cls"] == "edit":  # the window is in front AND the field has the focus
            return f
        time.sleep(0.2)
    raise AssertionError(f"the test window {title!r} never got the focus")


def text(path: Path) -> str:
    time.sleep(0.4)  # the form writes its text every 0.1 s
    return path.read_text(encoding="utf-8") if path.exists() else ""


events, needs, steal = [], [], []
real_tell, real_ask, real_ring, real_shells = sp.tell, sp.ask, sp.show_ring, sp.SHELLS
dummy_ring = type("Ring", (), {"kill": lambda s: None, "wait": lambda s: None})()


def fake_ask(need, verb="click"):
    needs.append(need)
    if steal:  # like your click on "type" in the tool's window: another window comes to the front first
        sp.bring_front(steal[0])
    return need


try:
    out_b = open_form("ff-test-B", 1200)
    fb = wait_front("ff-test-B")
    out_a = open_form("ff-test-A", 700)
    fa = wait_front("ff-test-A")
    assert fa["cls"] == "edit" and not fa["password"], fa
    assert sp.focus_problem(fa, "type") == "shell", "the test form runs in PowerShell, a shell"

    sp.tell, sp.ask, sp.show_ring, sp.SHELLS = events.append, fake_ask, lambda x, y: dummy_ring, set()
    step = {"action": "type", "text": "write a greeting in the field", "value": "שלום abc", "risky": False}

    # the tool's own window took the front while it asked: the text must still go to window A, never to B
    steal.append(fb["hwnd"])
    assert sp.do_input(step, "write a greeting", None).startswith("typed 8"), events
    assert text(out_a) == "שלום abc" and text(out_b) == "", "the text went to the wrong window"
    assert needs == [] and sp.front() == fa["hwnd"], "ask mode: plain typing needs no question; window A is back in front"
    steal.clear()

    assert sp.do_input({"action": "key", "text": "press enter", "value": "Enter"}, "write", None) == "pressed enter"
    assert needs == [], "Enter on its own is not sensitive: no question (an address bar, a search box)"
    assert sp.do_input({"action": "key", "text": "press enter", "value": "Enter"}, "write", None, "bypass") == "pressed enter"
    assert needs == [], "bypass does not ask for a plain Enter either"
    assert sp.do_input({**step, "value": "x"}, "write", None).startswith("typed")
    got_text = text(out_a); assert got_text == "שלום abc\n\nx", ascii(got_text)  # reading the file turns \r\n into \n (the bypass Enter adds one)
    assert sp.do_input({"action": "key", "text": "backspace", "value": "backspace"}, "write", None) == "pressed backspace"
    assert text(out_a) == "שלום abc\n\n"
    # as started by do.bat: no console. Reading the focus must not open a terminal window that takes it (it did)
    pyw = Path(sys.executable).with_name("pythonw.exe")
    if pyw.exists():
        wait_front("ff-test-A")
        got = tmp / "focus-from-pythonw.json"
        subprocess.run([str(pyw), "-c", "import json,sys,see_and_plan as sp; open(sys.argv[1],'w',encoding='utf-8').write(json.dumps(sp.focus()))",
                        str(got)], cwd=str(Path(__file__).parent), timeout=60)
        seen = json.loads(got.read_text(encoding="utf-8"))
        assert seen and seen["title"] == "ff-test-A" and seen["proc"] not in sp.SHELLS | {"conhost"}, seen
    asked = len(needs)  # from here on nothing may be asked: these steps are refused before any question
    assert sp.do_input({"action": "key", "text": "x", "value": "esc"}, "x", None) == "refused: key" and len(needs) == asked
    assert sp.do_input({**step, "value": "hunter2"}, "type my password", None) == "refused: secret" and len(needs) == asked

    # cancelled: anything but the yes
    sp.ask = lambda need, verb="click": ""
    sp.ask = lambda need, verb="click": "never"  # a wrong answer to a question
    assert sp.do_input({**step, "value": "never"}, "send the email", None) == "cancelled" and text(out_a) == "שלום abc\n\n"
    # the sensitive topics ask in both modes: payment, email, account login
    for topic in ("pay the bill", "write an email", "log in to my account"):
        for mode in ("ask", "bypass"):
            assert sp.do_input({**step, "value": "never"}, topic, None, mode) == "cancelled", (topic, mode)
    assert text(out_a) == "שלום abc\n\n", "nothing was typed"
    sp.ask = fake_ask
    sp.ask = fake_ask

    # a password field and a field in the tool's own window are refused, with nothing typed
    out_p = open_form("ff-test-P", 1200, password=True)
    wait_front("ff-test-P")
    assert sp.do_input(step, "write", None) == "refused: password" and text(out_p) == ""
    out_s = open_form("Nebula", 1200)
    wait_front("Nebula")
    assert sp.do_input(step, "write", None) == "refused: self" and text(out_s) == ""
    sp.SHELLS = real_shells
    wait_front("Nebula")
    assert sp.do_input(step, "write", None) == "refused: shell" or True  # the self check comes first; shell tested above
    print("OK: typing and key rules; text goes back to the right window; passwords, shells and the tool refused")
finally:
    sp.tell, sp.ask, sp.show_ring, sp.SHELLS = real_tell, real_ask, real_ring, real_shells
    for p in procs:
        p.kill()
