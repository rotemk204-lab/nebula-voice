@echo off
rem Opens the freefall-win window (Hebrew). No terminal stays open.
rem Haiku (Anthropic) plans AND picks each click from Windows' list. EVERY STEP SENDS A FULL SCREENSHOT TO ANTHROPIC.
rem Local model only: python see_and_plan.py --do
set FREEFALL_PLANNER=haiku
set FREEFALL_FINDER=haiku
start "" pythonw "%~dp0window.py"
