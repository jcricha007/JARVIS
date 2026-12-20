"""Opt-in desk controls. Inputs use mirrored coordinates measured in image widths."""
from dataclasses import dataclass
from math import dist, exp, hypot, isfinite


@dataclass(frozen=True)
class Action:
    name: str = "rest"
    x: float = 0.
    y: float = 0.
    twist: float = 0.
    step: int = 0


def pose(hand, pinching=False):
    if hand is None:
        return "absent"
    if hand.fist:
        return "grip"
    # Leave at least one of the other fingers out to distinguish a precision
    # pinch from the thumb resting on top of a closed grip.
    if hand.gap < (.48 if pinching else .32) and any(c != "-" for c in hand.fingers[2:]):
        return "pinch"
    if hand.fingers[1:] == "I---" and hand.gap > .55:
        return "point"
    if hand.fingers[1:] == "IMRP":
        return "open"
    return "rest"


def xy(hand):
    return hand.x, hand.y


class DeskControls:
    """Only emit relative changes. Shadow a new pose briefly before moving."""

    def __init__(self):
        self.locked = False
        self.last = None
        self.release_at = None
        self.latched = False
        self.wait_for_rest = False
        self.two_handed = False
        self.labels = ("absent", "absent")
        self._clear()

    def _clear(self):
        self.mode = None
        self.anchor = self.filtered = None
        self.stepped = False

    def _hold(self, now):
        self.release_at = None
        if self.mode != "lock":
            self._clear()
            self.mode, self.started = "lock", now
        if not self.latched and now-self.started >= .50:
            self.locked = not self.locked
            self.latched = True
            self.wait_for_rest = True
        return Action("release" if self.latched else "locking")

    def update(self, hands, now):
        if not isfinite(now) or (self.last is not None and not 0 < now-self.last <= .30):
            self._clear()
            self.release_at = self.last = None
            self.labels = ("absent", "absent")
            return Action()
        dt = now-self.last if self.last is not None else 0.
        self.last = now
        by_side = {h.side: h for h in hands}
        if (len(hands) != len(by_side) or set(by_side) - {"Left", "Right"} or
                any(not all(isfinite(v) for v in (h.x, h.y, h.angle, h.gap, *(h.index or ())))
                    for h in hands)):
            self._clear()
            self.labels = ("?", "?")
            self.release_at = None
            return Action("unclear")
        left, right = by_side.get("Left"), by_side.get("Right")
        l, r = self.labels = tuple(pose(h, old == "pinch")
                                   for h, old in zip((left, right), self.labels))
        if l == "grip":
            return self._hold(now)
        if self.release_at is None:
            self.release_at = now
        if now-self.release_at >= .25:
            self.latched = False
        if self.wait_for_rest:
            self._clear()
            if r not in ("absent", "open", "rest") or self.latched:
                return Action("release")
            self.wait_for_rest = False
        # An edit cannot turn into camera motion if the support hand drops.
        if r in ("rest", "open", "absent"):
            self.two_handed = False
        elif l != "absent":
            self.two_handed = True
        elif self.two_handed:
            self._clear()
            self.wait_for_rest = True
            return Action("release")
        if l == "point":
            mode, target = "choose", (left.index or xy(left))[:1]
        elif l == r == "pinch":
            mode, target = "separate", (dist(xy(left), xy(right)),)
        elif l == "open" and r in ("pinch", "grip"):
            mode = "move" if r == "pinch" else "turn"
            target = xy(right) if mode == "move" else (*xy(right), right.angle)
        elif l == "absent" and r in ("point", "pinch", "grip"):
            mode = {"point":"zoom", "pinch":"pan", "grip":"orbit"}[r]
            target = {"point": (right.y,), "pinch": xy(right),
                      "grip": (*xy(right), right.angle)}[r]
        else:
            self._clear()
            return Action()
        if self.locked and mode in ("orbit", "pan", "zoom", "separate"):
            self._clear()
            return Action("locked")
        if mode != self.mode:
            self.mode, self.started, self.stepped = mode, now, False
            self.anchor = self.filtered = target
            return Action(mode)
        age = now-self.started
        if mode == "choose":
            if self.stepped:
                return Action("chosen")
            dx = target[0]-self.anchor[0]
            if abs(dx) > .32:
                self.anchor = target
                self.started = now
                return Action("choose")
            if abs(dx) > .075 and age >= .09:
                self.stepped = True
                return Action("chosen", step=1 if dx > 0 else -1)
            return Action("choose")
        if age < .10:
            self.anchor = self.filtered = target
            return Action(mode)
        diff = [u-v for u, v in zip(target, self.filtered)]
        if len(diff) == 3:
            diff[2] = (diff[2]+180)%360-180
        if hypot(*diff[:2]) > .18 or (len(diff)==3 and abs(diff[2]) > 55):
            self.anchor = self.filtered = target
            return Action(mode)
        alpha = 1-exp(-dt/.045)
        self.filtered = tuple(a+b*alpha for a, b in zip(self.filtered, diff))
        d = [u-v for u, v in zip(self.filtered, self.anchor)]
        if hypot(*d[:2]) < (.008 if mode=="separate" else .004):
            d[:min(len(d), 2)] = [0.]*min(len(d), 2)
        if len(d)==3 and abs(d[2]) < 2.5:
            d[2] = 0.
        self.anchor = tuple(a+b for a, b in zip(self.anchor, d))
        if mode == "zoom":
            return Action(mode, y=-d[0])
        return Action(mode, *d)
