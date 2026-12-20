"""One camera-independent input path for desktop and worker."""
from dataclasses import replace
from math import dist, isfinite, sqrt
from .desk_controls import Action, DeskControls


class Tracks:
    """Bridge brief handedness errors only when the assignment is unambiguous."""
    def __init__(self):
        self.seen = {}
        self.confidence = 0.

    def assign(self, hands, now):
        self.seen = {s: h for s,h in self.seen.items() if 0 < now-h[0] <= .18}
        self.confidence = min((h.confidence for h in hands), default=0.)
        if not hands:
            return []
        if len(hands)>2 or any(not 0 <= h.confidence <= 1 or
                not (0 <= h.x <= 1 and 0 <= h.y <= 2 and 0 <= h.gap < 8 and
                     isfinite(h.angle) and isfinite(h.palm_size) and
                     all(isfinite(c) for c in (*(h.index or ()),*(h.middle or ()))))
                for h in hands):
            self.confidence = 0.
            return None
        out = []
        for h in hands:
            near = sorted((dist((h.x,h.y),p),s) for s,(_,p) in self.seen.items())
            side = h.side
            if near and near[0][0] < .085 and (len(near)==1 or near[1][0]-near[0][0] > .05):
                if h.confidence < .78 or (len(hands)==2 and hands[0].side==hands[1].side):
                    side = near[0][1]
            if side not in ("Left","Right") or h.confidence < .55:
                return None
            out.append(replace(h,side=side))
        if len(out)==2 and out[0].side == out[1].side:
            if not (all(h.fist for h in out) or all(h.prayer for h in out)):
                return None
        else:
            for h,raw in zip(out,hands):
                if h.side == raw.side and raw.confidence >= .65:
                    self.seen[h.side] = (now,(h.x,h.y))
        return out


class Session:
    def __init__(self, mirror=None, gain=1., pinch=.32):
        self.mirror = mirror
        self.gain = gain
        self.pinch = pinch
        self.enabled = True
        self.precision = False
        self.gains = {}
        self.controls = DeskControls(pinch)
        self.tracks = Tracks()
        self.hands = []
        self.last_good = None
        self.lost = False

    def reset(self, *, neutral=True):
        lock = self.controls.locked
        self.controls = DeskControls(self.pinch)
        self.controls.locked = lock
        self.controls.wait_for_rest = neutral
        self.tracks = Tracks()
        self.hands = []
        self.last_good = None
        self.lost = False

    def update(self, raw, stamp, received=None, scale=1.):
        if not self.enabled:
            return Action("disabled")
        if not isfinite(stamp) or (received is not None and not 0 <= received-stamp < .20):
            self.reset()
            self.lost = True
            return Action("lost")
        hands = [self.mirror.hand(h) for h in raw] if self.mirror else list(raw)
        tracked = self.tracks.assign(hands,stamp)
        self.hands = tracked or []
        if tracked is None:
            self.controls.update([],stamp)
            self.lost = True
            return Action("unclear")
        if tracked:
            self.last_good = stamp
        self.lost = not tracked and self.last_good is not None and stamp-self.last_good > .15
        a = self.controls.update(self.hands,stamp)
        if not tracked and not self.lost and self.last_good is not None and a.name=="rest":
            return Action("gap")
        if self.lost and a.name=="rest":
            return Action("lost")
        if not (a.x or a.y or a.twist):
            return a
        k = self.gain*self.gains.get(a.name,1.)*(.32 if self.precision else 1.)
        if a.name in ("pan","move","turn","orbit","rotate"):
            k /= sqrt(max(.65,min(3.5,scale)))
        return replace(a,x=max(-1.,min(1.,a.x*k)),y=max(-1.,min(1.,a.y*k)),
                       twist=max(-180.,min(180.,a.twist*k)))
