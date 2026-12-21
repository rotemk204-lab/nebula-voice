"""Self-check for endpoint.py: when does recording stop? No microphone needed.

    python test_endpoint.py
"""

from endpoint import Endpointer

CHUNK = 0.1


def run(levels, **kw):
    """levels: list of (rms, seconds) blocks. Returns (seconds when it stopped or None, heard)."""
    e = Endpointer(**kw)
    for rms, secs in levels:
        for _ in range(round(secs / CHUNK)):
            if e.feed(rms, CHUNK):
                return round(e.t, 1), e.heard
    return None, e.heard


QUIET, LOUD = 0.0006, 0.03

# 1 s of room, 1 s of speech, then quiet: stops 1.2 s after the speech ends (at 3.2 s), heard
assert run([(QUIET, 1), (LOUD, 1), (QUIET, 3)]) == (3.2, True)
# a short pause inside a sentence (0.5 s) does not end it
assert run([(QUIET, 1), (LOUD, 1), (QUIET, 0.5), (LOUD, 1), (QUIET, 3)]) == (4.7, True)
# nobody speaks: gives up at 8 s with nothing heard (so no transcription of noise)
assert run([(QUIET, 12)]) == (8.0, False)
# one click (a single loud chunk) is not speech
assert run([(QUIET, 1), (LOUD, 0.1), (QUIET, 12)]) == (8.0, False)
# a long talker is cut at 30 s
assert run([(QUIET, 1), (LOUD, 40)], max_seconds=30.0) == (30.0, True)
# a noisy room (0.01) still works: speech 0.06 is above four times the noise
assert run([(0.01, 1), (0.06, 1), (0.01, 3)]) == (3.2, True)
# sensitivity: a soft voice (0.02) counts by default, but not when only a close, loud voice should (min 0.03)
assert run([(QUIET, 1), (0.02, 1), (QUIET, 3)]) == (3.2, True)
assert run([(QUIET, 1), (0.02, 1), (QUIET, 10)], min_threshold=0.03) == (8.0, False)
print("ok: stops 1.2 s after speech, ignores pauses and clicks, gives up on silence, 30 s limit")
