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
    index: tuple[float, float] | None = None
    middle: tuple[float, float] | None = None
    prayer: bool = False
    palm_size: float = 0.  # projected palm span in image widths

    confidence: float = 1.  # handedness score, not a gesture probability
    landmarks: tuple = ()

    @property
    def pointing(self):
        return self.fingers == "-I---" and self.gap > .50

    @property
    def pinky(self):
        return self.fingers in ("----P", "T---P")

    @property
    def fist(self):
        return self.fingers in ("-----", "T----")

    @classmethod
    def measure(cls, landmarks, aspect, world=None, side="", confidence=1.):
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
        # A tucked thumb can be straight while resting across the palm.
        # Project onto the pinky-to-index axis in the hand's 3D frame.
        axis = [a-b for a, b in zip(p[5], p[17])]
        outward = sum((a-b)*u for a, b, u in zip(p[4], p[5], axis))
        thumb = (alignment(p[2], p[3], p[4]) > .35 and
                 outward > .06*sum(u*u for u in axis))
        three = thumb and straight == [True, True, False, False]
        forward = sum((p[i][2]-p[i+3][2])/max(1e-8, dist(p[i], p[i+3]))
                      for i in (5, 9))/2
        # Use the across-palm vector since fingers pointed at the lens foreshorten.
        a, b = points[5], points[17]
        angle = degrees(atan2(b[1]-a[1], b[0]-a[0]))
        fingers = "".join(k if up else "-" for k, up in zip("TIMRP", [thumb, *straight]))
        # In a prayer pose the index knuckle is farther from the camera
        # than the little knuckle. The visible palm also narrows in profile.
        # Use ratios so the pose survives changes of distance and mirroring.
        rise = points[0][1] - points[12][1]
        reach = dist(points[0], points[12])
        depth_ratio = axis[2] / max(1e-8, hypot(*axis))
        narrow = dist(a, b) < .55 * dist(points[0], points[9])
        prayer = (straight[0] and straight[1] and sum(straight) >= 3
                  and rise > .78 * reach and reach > 1.25 * size
                  and (depth_ratio > .50 or (narrow and depth_ratio > -.20)))
        return cls(x, y, gap, three, forward, angle, side, fingers,
                   points[8], points[12], prayer, size, confidence, tuple(points))


@dataclass(frozen=True)
class Motion:
    mode: str = "idle"
    dx: float = 0.
    dy: float = 0.
    zoom: float = 1.
    roll: float = 0.
    spread: float = 0.
    yaw: float = 0.
    pitch: float = 0.


class Controller:
    """Exclusive modes. The first observation sets a baseline, never a command."""

    def __init__(self, pinch=.32, gain=1.):
        if not .15 <= pinch <= .6 or not .2 <= gain <= 3:
            raise ValueError("Use pinch 0.15–0.60 and gain 0.2–3")
        self.pinch, self.gain = pinch, gain
        self.reset()

    def reset(self):
        self.locked = False
        self.last = None
        self._clear_motion()
        self.signal = self.released = None
        self.consumed = False
        return Motion()

    def _clear_motion(self):
        self.center = None
        self.mode = "idle"
        self.side = ""
        self.after_pair = self.after_grab = -1.

    def _hold(self, signal, now):
        # Stop on the first frame. Latch only on a stable signal. Require
        # continuous release before a second signal can toggle the lock.
        if signal:
            self._clear_motion()
            self.released = None
            if not self.consumed:
                if self.signal != signal:
                    self.signal, self.since = signal, now
                if now-self.since >= .16:
                    self.locked = not self.locked
                    self.consumed = True
            return Motion("locked" if self.locked else "resume" if self.consumed else "hold")
        self.signal = None
        if self.released is None:
            self.released = now
        if now-self.released >= .30:
            self.consumed = False
        if self.locked:
            return Motion("locked")
        if self.consumed:
            return Motion("resume")
        return None

    def update(self, hands, now):
        if not isfinite(now):
            self._clear_motion()
            self.signal = self.released = self.last = None
            return Motion("locked" if self.locked else "idle")
        if self.last is not None and (now <= self.last or now-self.last > .35):
            self._clear_motion()
            self.signal = self.released = None
        dt = now-self.last if self.last is not None else 0.
        self.last = now
        if (len(hands) > 2 or
                any(not (0 <= h.x <= 1 and 0 <= h.y <= 2 and 0 <= h.gap < 8 and
                         isfinite(h.angle) and isfinite(h.depth) and
                         (h.index is None or all(isfinite(c) for c in h.index))) for h in hands)):
            hands = []
        signal = None
        if len(hands) == 2 and all(h.pinky for h in hands):
            signal = "pinkies"
        elif any(h.side == "Left" and h.pointing for h in hands):
            signal = "left"
        stopped = self._hold(signal, now)
        if stopped:
            return stopped
        if not hands:
            self.mode = "idle"
            self.center = None
            return Motion()
        h = hands[0]
        center = (h.x, h.y)
        if len(hands) == 2:
            self.after_pair = now + .28
            self.center = None
            a, b = sorted(hands, key=lambda hand: hand.x)
            separation = hypot(b.x-a.x, b.y-a.y)
            if a.fist and b.fist:
                self.after_grab = now + .22
                if separation < .09 or b.x-a.x < .04:
                    self.mode = "idle"
                    return Motion()
                mode = "rotate"
                target = ((a.x+b.x)/2, (a.y+b.y)/2, degrees(atan2(b.y-a.y, b.x-a.x)))
            elif now < self.after_grab or a.pinky or b.pinky or a.fist or b.fist:
                # Avoid changing spacing while making or releasing a grip.
                self.mode = "idle"
                return Motion()
            else:
                mode, target = "assembly", (separation,)
        else:
            if now < self.after_pair:
                self.mode = "idle"
                return Motion()
            if self.center and (dist(center, self.center) > .19 or
                                (h.side and self.side and h.side != self.side)):
                self.mode = "idle"
            self.center, self.side = center, h.side
            if h.pointing and h.side == "Right":
                mode, target = "pan", h.index if h.index is not None else center
            elif h.three:
                # The screen-plane knuckle angle works even when forward depth
                # is uncertain. Three extended digits now have only one meaning.
                mode, target = "roll", (h.angle,)
            elif h.pointing or h.pinky:
                self.mode = "idle"
                return Motion()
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
        if mode in ("roll", "rotate"):
            diff[-1] = (diff[-1]+180) % 360 - 180
        if mode == "rotate" and hypot(*diff[:2]) > .23:
            return baseline()
        if hypot(*diff) > {"pan": .24, "roll": 65, "assembly": .30, "zoom": 1.7, "rotate": 55}[mode]:
            return baseline()
        alpha = 1-exp(-dt/.032)
        self.filtered = tuple(a+b*alpha for a, b in zip(self.filtered, diff))
        delta = [a-b for a, b in zip(self.filtered, self.anchor)]
        if mode == "rotate":
            # Independent translation and twist dead bands. Distance between
            # the grips never changes the explosion level.
            if hypot(*delta[:2]) < .004:
                delta[:2] = [0., 0.]
            if abs(delta[2]) < 1.5:
                delta[2] = 0.
            self.anchor = tuple(a+d for a, d in zip(self.anchor, delta))
            def angle(v):
                return max(-20., min(20., self.gain*v))
            return Motion("rotate", yaw=angle(250*delta[0]), pitch=angle(250*delta[1]),
                          roll=angle(delta[2]))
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
