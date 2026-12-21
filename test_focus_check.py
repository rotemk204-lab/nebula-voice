"""Self-check: typing into an address bar changes the field's name and place; that is not a different field.
A different window, or a different kind of field, still counts as moved.

    python test_focus_check.py
"""

import see_and_plan as sp

before = {"hwnd": 10, "name": "", "type": "Edit", "proc": "chrome", "rect": (100, 50, 900, 80)}
typed = {**before, "name": "https://www.spy.com/", "rect": (100, 52, 900, 82)}  # text in the box moved it
other_window = {**before, "hwnd": 11}
other_field = {**before, "type": "Button"}
assert sp.same_field(before, typed), "the name and place changed: still the same field"
assert not sp.same_field(before, other_window), "another window must count as moved"
assert not sp.same_field(before, other_field), "another kind of field must count as moved"
assert not sp.same_field(before, None), "no focus at all must count as moved"
print("ok: address-bar text does not count as moved; another window or field does")
