"""Mirrored x-right, y-down coordinates in image widths. Positive roll is clockwise."""
from dataclasses import dataclass
from math import atan2, degrees, dist, exp, hypot, isfinite


def alignment(a, b, c):
    """1 for a straight joint, -1 for fully folded."""
    u = [y-x for x, y in zip(a, b)]
    v = [y-x for x, y in zip(b, c)]
    return sum(x*y for x, y in zip(u, v))/max(1e-10, hypot(*u)*hypot(*v))


@dataclass(frozen=True)
class Hand:
    x: float
    y: float
    gap: float
    three: bool = False
    depth: float = 0.   # forward component of extended fingers
    angle: float = 0.   # knuckle line, degrees
    side: str = ""
    fingers: str = ""

    @classmethod
    def measure(cls, landmarks, aspect, world=None, side=""):
        points = [(p.x, p.y/aspect) for p in landmarks]
        p = ([(a.x, a.y, a.z) for a in world] if world else
             [(x, y, getattr(a, "z", 0.)) for (x, y), a in zip(points, landmarks)])
        if len(p) != 21 or not all(isfinite(v) for pt in p for v in pt):
            raise ValueError("Invalid landmarks")
        palm = [points[i] for i in (0, 5, 9, 13, 17)]
        x, y = (sum(axis)/len(palm) for axis in zip(*palm))
        # A rotated palm can look very narrow. Use both dimensions.
        size = max(dist(points[5], points[17]), dist(points[0], points[9]))
        if size < .012:
            raise ValueError("Move closer")
        gap = dist(points[4], points[8])/size
        straight = [alignment(p[i], p[i+1], p[i+3]) > .52 and
                    dist(p[0], p[i+3]) > 1.06*dist(p[0], p[i+1])
                    for i in (5, 9, 13, 17)]
        thumb = (alignment(p[2], p[3], p[4]) > .35 and
                 dist(p[4], p[9]) > .52*dist(p[5], p[17]))
        three = thumb and straight == [True, True, False, False]
        forward = sum((p[i][2]-p[i+3][2])/max(1e-8, dist(p[i], p[i+3]))
                      for i in (5, 9))/2
        # Use the across-palm vector since fingers pointed at the lens foreshorten.
        a, b = points[5], points[17]
        angle = degrees(atan2(b[1]-a[1], b[0]-a[0]))
        fingers = "".join(k if up else "-" for k, up in zip("TIMRP", [thumb, *straight]))
        return cls(x, y, gap, three, forward, angle, side, fingers)


@dataclass(frozen=True)
class Motion:
    mode: str = "idle"
    dx: float = 0.
    dy: float = 0.
    zoom: float = 1.
    roll: float = 0.
    spread: float = 0.


class Controller:
    """Exclusive modes. The first observation sets a baseline, never a command."""

    def __init__(self, pinch=.32, gain=1.):
        if not .15 <= pinch <= .6 or not .2 <= gain <= 3:
            raise ValueError("Use pinch 0.15–0.60 and gain 0.2–3")
        self.pinch, self.gain = pinch, gain
        self.reset()

    def reset(self):
        self.last = self.center = None
        self.mode = "idle"
        self.side = ""
        self.after_pair = -1.
        return Motion()

    def update(self, hands, now):
        if not isfinite(now):
            return self.reset()
        if self.last is not None and (now <= self.last or now-self.last > .35):
            self.reset()
        dt = now-self.last if self.last is not None else 0.
        self.last = now
        if (not 1 <= len(hands) <= 2 or
                any(not (0 <= h.x <= 1 and 0 <= h.y <= 2 and 0 <= h.gap < 8 and
                         isfinite(h.angle) and isfinite(h.depth)) for h in hands)):
            self.mode = "idle"
            self.center = None
            return Motion()
        h = hands[0]
        center = (h.x, h.y)
        if len(hands) == 2:
            self.after_pair = now + .28
            mode, target = "assembly", (dist(center, (hands[1].x, hands[1].y)),)
            self.center = None
        else:
            if now < self.after_pair:
                self.mode = "idle"
                return Motion()
            if self.center and (dist(center, self.center) > .19 or
                                (h.side and self.side and h.side != self.side)):
                self.mode = "idle"
            self.center, self.side = center, h.side
            if h.three:
                if h.depth > (.46 if self.mode == "roll" else .66):
                    mode, target = "roll", (h.angle,)
                else:
                    mode, target = "pan", center
            else:
                mode, target = "zoom", (min(1.7, h.gap),)

        def baseline():
            self.mode = mode
            self.filtered = self.anchor = target
            self.direction = 0
            self.pinched = h.gap <= self.pinch
            return Motion(mode)

        if mode != self.mode:
            return baseline()
        diff = [a-b for a, b in zip(target, self.filtered)]
        if mode == "roll":
            diff[0] = (diff[0]+180) % 360 - 180
        if hypot(*diff) > {"pan": .24, "roll": 65, "assembly": .30, "zoom": 1.7}[mode]:
            return baseline()
        alpha = 1-exp(-dt/.032)
        self.filtered = tuple(a+b*alpha for a, b in zip(self.filtered, diff))
        delta = [a-b for a, b in zip(self.filtered, self.anchor)]
        # Larger onset and reversal thresholds prevent stationary hands from drifting.
        sign = 1 if delta[0] > 0 else -1
        moving = self.direction and (mode == "pan" or sign == self.direction)
        threshold = {"zoom": (.055 if self.pinched else .095, .025), "roll": (3., 1.1), "pan": (.006, .003),
                     "assembly": (.014, .006)}[mode][bool(moving)]
        if hypot(*delta) < threshold:
            return Motion(mode)
        self.anchor = self.filtered
        self.direction = sign

        def scale(value, limit):
            return max(-limit, min(limit, value*self.gain))

        if mode == "pan":
            return Motion(mode, dx=scale(delta[0], .10), dy=scale(delta[1], .10))
        if mode == "roll":
            return Motion(mode, roll=scale(delta[0], 30))
        if mode == "assembly":
            return Motion(mode, spread=scale(delta[0]*2.5, .35))
        return Motion(mode, zoom=exp(scale(delta[0]*.85, .65)))
