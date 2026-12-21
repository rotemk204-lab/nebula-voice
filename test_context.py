"""The planner gets earlier requests as context; the plain request (risk words, log) stays clean."""
import see_and_plan as sp

sp.RECENT.clear()
assert sp.ctx("תפתח את כרום") == "תפתח את כרום"
sp.RECENT.extend(["open the calendar", "search for flights"])
got = sp.ctx("להמשיך")
assert got.startswith("להמשיך") and "open the calendar" in got and "search for flights" in got, got
sp.RECENT.extend(["a", "b", "c", "d"])
assert "open the calendar" not in sp.ctx("x"), "only the last three are used"
assert sp.words("pay the bill") & sp.RISKY_WORDS, "risk words are checked on the plain request"
sp.RECENT.clear()
print("ok: context is added for the planner only, last three requests")
