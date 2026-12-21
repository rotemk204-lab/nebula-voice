"""Decides when the user has finished talking, from the loudness (RMS) of consecutive short chunks.

Pure Python on purpose: voice_listen.py feeds it numbers, and test_endpoint.py checks it without a microphone.
"""
EPS = 1e-6  # the chunk lengths add up in floating point: 80 x 0.1 is 7.999999999999999


class Endpointer:
    """feed() each chunk's RMS and length in seconds; done becomes True when the recording should stop.

    Speech starts after two loud chunks in a row. It ends after `quiet_after` seconds of quiet. If nobody speaks for
    `give_up` seconds, it stops with heard == False (the caller then skips transcription: Whisper invents text for noise).
    """

    def __init__(self, quiet_after: float = 1.2, give_up: float = 8.0, max_seconds: float = 30.0,
                 min_threshold: float = 0.004, max_threshold: float = 0.03):
        self.quiet_after, self.give_up, self.max_seconds = quiet_after, give_up, max_seconds
        self.min_threshold, self.max_threshold = min_threshold, max_threshold
        self.t = 0.0
        self.quiet = 0.0
        self.loud_run = 0
        self.heard = False
        self.done = False
        self.first = []  # the first few chunks: the room's noise level (the smallest one, in case speech starts early)

    def threshold(self) -> float:
        """Four times the room's noise, but never below min_threshold (quiet rooms) or above max_threshold."""
        floor = min(self.first) if self.first else 0.0
        return min(max(self.max_threshold, self.min_threshold), max(self.min_threshold, 4 * floor))

    def feed(self, rms: float, seconds: float) -> bool:
        if self.done:
            return True
        self.t += seconds
        if len(self.first) < 5:
            self.first.append(rms)
        loud = rms > self.threshold() and len(self.first) >= 3  # three chunks to learn the noise level first
        if loud:
            self.loud_run += 1
            self.quiet = 0.0
            if self.loud_run >= 2:
                self.heard = True
        else:
            self.loud_run = 0
            if self.heard:
                self.quiet += seconds
        if self.heard and self.quiet >= self.quiet_after - EPS:
            self.done = True
        elif not self.heard and self.t >= self.give_up - EPS:
            self.done = True
        elif self.t >= self.max_seconds - EPS:
            self.done = True
        return self.done
