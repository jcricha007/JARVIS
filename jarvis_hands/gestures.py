"""Coordinates are mirrored, x right and y down, in units of image width."""
from dataclasses import dataclass
from math import dist, exp, hypot, isfinite, log


@dataclass(frozen=True)
class Hand:
    x: float
    y: float
    gap: float  # thumb to index distance / palm width

    @classmethod
    def measure(cls, landmarks, aspect):
        def xy(i):
            return landmarks[i].x, landmarks[i].y / aspect

        width = dist(xy(5), xy(17))
        if not .035 <= width <= .65:
            raise ValueError("Palm too small or edge-on")
        x, y = (sum(axis) / 2 for axis in zip(xy(4), xy(8)))
        return cls(x, y, dist(xy(4), xy(8)) / width)


@dataclass(frozen=True)
class Motion:
    mode: str = "release"
    dx: float = 0.
    dy: float = 0.
    zoom: float = 1.


class Controller:
    """Re-arm with an open hand. Ignore stale frames and rebase on mode changes."""

    def __init__(self, pinch=.32, gain=1.):
        if not .15 <= pinch <= .6 or not .2 <= gain <= 3:
            raise ValueError("Use pinch 0.15–0.60 and gain 0.2–3")
        self.pinch, self.gain = pinch, gain
        self.reset()

    def reset(self):
        self.last = None
        self.armed = False
        self.start = None
        self.count = 0
        self.anchor = None
        self.filtered = None
        return Motion()

    def update(self, hands, now):
        if (not isfinite(now) or not 1 <= len(hands) <= 2 or
                any(not (0 <= h.x <= 1 and 0 <= h.y <= 2 and 0 <= h.gap < 8)
                    for h in hands)):
            return self.reset()
        dt = 0 if self.last is None else now - self.last
        if dt < 0 or dt > .20:
            self.reset()
        self.last = now
        if all(h.gap >= self.pinch + .16 for h in hands):
            self.reset()
            self.armed = True
            self.last = now
            return Motion("ready")
        if not self.armed:
            return Motion()
        threshold = self.pinch + (.16 if self.count else 0)
        tips = [(h.x, h.y) for h in hands if h.gap < threshold]
        n = len(tips)
        if n < self.count:
            return self.reset()
        if not n:
            return Motion("ready")
        x, y = (sum(axis) / n for axis in zip(*tips))
        span = dist(*tips) if n == 2 else 1.
        if span < .08:
            return self.reset()
        point = x, y, log(span)
        if n != self.count:
            self.count, self.start = n, now
            self.anchor = self.filtered = point
            return Motion("hold")
        delta = [a-b for a, b in zip(point, self.filtered)]
        if hypot(*delta[:2]) > .14 or abs(delta[2]) > .42:
            return self.reset()
        if now - self.start < .075:
            self.anchor = self.filtered = point
            return Motion("hold")
        alpha = 1 - exp(-dt / .042)
        self.filtered = tuple(a + d*alpha for a, d in zip(self.filtered, delta))
        dx, dy, dz = (a-b for a, b in zip(self.filtered, self.anchor))
        # Accumulate sub-threshold movement until it clears the dead band.
        if hypot(dx, dy) < .0025:
            dx = dy = 0.
        if abs(dz) < .012:
            dz = 0.
        self.anchor = tuple(a+b for a, b in zip(self.anchor, (dx, dy, dz)))

        def scale(v, limit):
            return max(-limit, min(limit, v*self.gain))

        return Motion("orbit" if n == 1 else "pan_zoom",
                      scale(dx, .08), scale(dy, .08), exp(scale(dz, .18)))
