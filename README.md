# Nebula

A hands-free voice assistant for Windows that sees your screen and controls your computer. Built on Claude.

You speak (Hebrew), it plans and acts, with a safety gate and an Esc-twice kill switch.
The folder and code still use the old working name, freefall-win.

Ideas come from [freefall](https://github.com/walidboulanouar/freefall) (MIT).
No code is copied from it without review.

## Use (version 1: see and plan)

Double-click `run.bat`, type what you want, press Enter. Or from a terminal:

```powershell
python see_and_plan.py "open Notepad and write hello"
```

It takes one screenshot of the main screen, asks a model for a numbered plan,
prints it, and deletes the screenshot. It never clicks or types.

- **Default: local.** The screenshot goes to [Ollama](https://ollama.com) on
  `127.0.0.1` and never leaves the PC. Model `qwen3.5:9b` at temperature 0
  (on the real screen: 6 of 6 taskbar requests right with the list, 5-6 of 6
  from the picture alone). The first call loads the model (about 8 s), later
  ones take 2-3 s.
  Windows itself lists what can be clicked (taskbar and every visible window,
  with exact positions and the window each thing is in); the model picks from
  that list instead of guessing pixels. For things not in the list (some apps
  report few buttons) it points from the picture. The tool's own window is
  left out of the list and blacked out in the screenshot. A copy of the screenshot opens with a numbered red ring on
  each spot. Enter deletes it.
- **`--claude`:** sends the screenshot to Anthropic through the `claude` CLI
  (model `haiku`), after you press Enter. The CLI runs locked down:
  `--restricted --tools Read`, in a folder that holds only the screenshot.

## Desktop shortcut

After downloading, run once:

```
powershell -ExecutionPolicy Bypass -File install_shortcut.ps1
```

A **Nebula** shortcut with the Nebula icon appears on the desktop; double-click it to start the tool
(it runs `do.bat`). To remove it, delete `Nebula.lnk` from the desktop. `nebula.ico` is made by
`make_icon.py` from the same drawing as the live icon.

## The window (version 6)

Double-click `do.bat` (Haiku; see below). A small Hebrew window opens (Edge in app mode, always on
top, on the right): type the request, press בצע, and answer each click with
לחץ / בטל. עצור stops. Closing the window ends the tool. The page talks only to
`window.py` on 127.0.0.1, at an address with a random secret; requests without
it, from another host name, or not JSON are refused. No terminal stays open.

The same loop still runs in a terminal with `python see_and_plan.py --do`.

`do.bat` uses Haiku (or `--do --haiku`, or `--planner haiku` for the plan only):
Haiku plans the steps and picks each click from Windows' list. **Every plan and
every click sends a full screenshot of your screen to Anthropic** (through the
locked-down `claude` CLI, Read only); the window says so before it starts. For
the local model only, where nothing leaves the computer (weaker: it misreads
requests like "a new note"), run `python see_and_plan.py --do` in a terminal. The ring, your confirmation,
the name check and the screen check before the click are the same. In no-click
tests Haiku got requests like "switch to chat in Claude, then back to Code" right where the
local model did not: it was given Windows' list while planning, and told to
prefer controls inside the app over taskbar icons.

## Do it (version 5)

`python see_and_plan.py --do "request"`. It plans once, then for each step takes
a fresh screenshot, finds where to click, draws a red ring on the real screen
and waits:

- Enter clicks there, once. A guess from the picture (not from Windows' list)
  needs `y`; a risky step (send, delete, pay, password) needs `yes`. Anything
  else cancels the rest.
- Right before the click it checks the button is still under the ring; if the
  window closed or moved, it does not click.
- "wait" steps wait (at most 10 s). At most 10 steps. Esc twice, in any
  window, stops it.
- Each run is logged to `logs/runs.jsonl` (request, Windows' list, steps,
  outcome; no screenshot; not in git).

## Training log (version 9)

Every step is one row in `logs/runs.jsonl` (local, not in git): what you asked, the model, Windows' list, the
step, and what happened: approved (`clicked`, `typed`, `pressed`), `cancelled`, `wrong`, stopped or refused.
Clicks also note if the spot came from Windows' list, if there was doubt, and if it was risky. The window has a
**טעות** button next to בטל: it cancels and writes `wrong`, the strongest sign for later training. No screenshots
are saved and typed text never is. `python training_log.py` counts approved, cancelled and wrong per model.
`secs` in each row is how long each part of the step took (the first row of a request also holds the planning);
the summary shows the median per part, slowest first.
Nothing is sent anywhere and nothing is trained yet.

## Typing and keys (version 8)

A plan can now also write text and press keys. A write is a click on the field
followed by a "type" step. Rules, all checked in code:

- The red ring is drawn on the field that has the focus, and the window shows
  the exact text and the field's window. It types only after your `y`; Enter
  (which can send or run something) and any risky step need `yes`.
- **Never** a password or secret: a password word in the request, the step or
  the text refuses it, and so does a password field.
- **Never** into a terminal (text typed there runs as a command), nor into this
  tool's own window.
- Only a text field: if the focus is on something else it says so and stops.
- One line, at most 300 characters. Keys: Enter, Tab, Backspace, Delete, the
  arrows, Home, End, PageUp/Down, Ctrl+A/C/Z/F/S. No Esc (it is the kill
  switch), no Windows or Alt keys, no Ctrl+V/X.
- Your click on "type" brings this tool's window to the front, so it goes back
  to the field's window first, checks the same field still has the focus, and
  stops mid-text if another window comes to the front or Esc is pressed twice.
- The typed text is not written to the log, only its length.

Needs Python 3.11+ and Ollama (or the `claude` CLI); no packages.

Self-checks without a model:

- `python test_capture.py`: capture (and the blackout of the tool's window),
  the Windows list and its ranking, the red ring, and one click on a test
  window of its own. Don't touch the mouse for a few seconds.
- `python test_window.py`: who may talk to the window's server, and that its
  answers and stop reach the loop.
- `python test_training_log.py`: wrong, cancelled and approved are logged per step, typed text is not,
  and the summary counts them. No screen or keyboard.
- `python test_typing.py`: the typing and key rules, and real typing into test
  windows it opens itself (text goes back to the right window; passwords,
  terminals and the tool's own window are refused). It types only harmless text,
  never Esc. Don't touch the keyboard or mouse for a few seconds.

## How we work

- Every change goes on its own branch and lands through a pull request.
- Small, readable code. No feature without a reason.
- New dependencies are vetted first.

## License

MIT (see `LICENSE`). You may use, change, share and sell Nebula; keep the copyright
and license notice in your copy.

Not part of this repository: you download or use them yourself, each under its own license.

| Part | License |
|---|---|
| Hebrew speech model [ivrit-ai/whisper-large-v3-turbo-ct2](https://huggingface.co/ivrit-ai/whisper-large-v3-turbo-ct2), based on OpenAI Whisper | Apache-2.0 |
| `faster-whisper`, `ctranslate2`, `sounddevice` | MIT |
| `numpy` | BSD-3-Clause |
| NVIDIA cuBLAS and cuDNN (GPU speed) | NVIDIA license |
| Microsoft Edge, Windows | Microsoft terms |
| Claude API (Anthropic) | Anthropic terms |
| Ideas from [freefall](https://github.com/walidboulanouar/freefall) | MIT |
