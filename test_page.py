"""Self-check for the window's page script (needs Node): no syntax error, and the wake word is read right.

    python test_page.py
"""

import re
import subprocess
import tempfile
from pathlib import Path

import window

js = re.search(r"<script>(.*)</script>", window.PAGE, re.S).group(1)
folder = Path(tempfile.mkdtemp(prefix="ff-page-"))
(folder / "page.js").write_text(js, encoding="utf-8")
r = subprocess.run(["node", "--check", str(folder / "page.js")], capture_output=True, text=True, encoding="utf-8")
assert r.returncode == 0, r.stderr[:500]

fn = re.search(r"(function stripWake.*?\n}\n)", js, re.S).group(1)
cases = [("סני, תפתח את כרום", "תפתח את כרום"), ("סני", ""), ("  סני תפתח", "תפתח"), ("תפתח את כרום", None),
         ("סניף הלך", None), ("הי סני תפתח", "תפתח"), ("הטלוויזיה אומרת משהו סני תפתח כרום", "תפתח כרום"), ("אמרתי סניף", None), ("סני: תכתוב מייל", "תכתוב מייל"), ("Sunny, תפתח את כרום", "תפתח את כרום"), ("סאני תפתח", "תפתח"), ("sunday open", None), ("סוני, תפתח", "תפתח")]
lines = [f'{{ const got = stripWake({c!r}); if (got !== {w!r}) {{ console.log("FAIL", {c!r}, got); bad++; }} }}'.replace("None", "null")
         for c, w in cases]
# Python reprs of str are valid JS string literals for these simple strings; the expected None becomes null
test = 'const $ = id => ({value: "סני, סאני, סוני, sunny, sonny, sani"});\nlet bad = 0;\n' + fn + "\n".join(lines) + '\nconsole.log(bad === 0 ? "ok" : "FAILED");'
(folder / "wake.js").write_text(test, encoding="utf-8")
out = subprocess.run(["node", str(folder / "wake.js")], capture_output=True, text=True, encoding="utf-8")
assert out.stdout.strip() == "ok", out.stdout + out.stderr
empty = 'const $ = id => ({value: ""});\n' + fn + 'console.log(stripWake("תפתח את כרום") === "תפתח את כרום" ? "ok" : "FAILED");'
(folder / "empty.js").write_text(empty, encoding="utf-8")
out = subprocess.run(["node", str(folder / "empty.js")], capture_output=True, text=True, encoding="utf-8")
assert out.stdout.strip() == "ok", out.stdout + out.stderr  # no wake word set: every sentence runs
print("ok: the page script has no syntax error, and the wake word סני is read right")
