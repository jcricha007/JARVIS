"""Opt-in desk controls. Inputs use mirrored coordinates measured in image widths."""
from collections import deque
from dataclasses import dataclass
from math import atan2, copysign, degrees, dist, exp, hypot, isfinite, log


@dataclass(frozen=True)
class Action:
    name: str = "rest"
    x: float = 0.
    y: float = 0.
    twist: float = 0.
    step: int = 0


def pose(hand, pinching=False, pinch=.32):
    if hand is None:
        return "absent"
    # An isolated left index always wins, even with the thumb tucked.
    if hand.side == "Left" and hand.fingers[1:] == "I---":
        return "point"
    if hand.fist:
        return "grip"
    # Leave at least one of the other fingers out to distinguish a precision
    # pinch from the thumb resting on top of a closed grip.
    if hand.gap < (pinch*1.5 if pinching else pinch) and any(c != "-" for c in hand.fingers[2:]):
        return "pinch"
    if hand.prayer:
        return "prayer"
    if hand.side == "Left" and hand.fingers[1:] == "IM--":
        return "swipe"
    if hand.fingers == "-I---" and hand.gap > .50:
        return "point"
    if hand.fingers[1:] == "IMRP":
        return "open"
    return "rest"


def xy(hand):
    return hand.x, hand.y


def swipe_point(hand):
    if hand.index and hand.middle:
        return tuple((a+b)/2 for a,b in zip(hand.index,hand.middle))
    return hand.index or xy(hand)


class Swipe:
    """One step per directed stroke, rearmed by release or a short pause."""
    def __init__(self):
        self.clear()

    def clear(self):
        self.samples = deque()
        self.fired = False
        self.progress = 0.

    DISTANCE = .052
    GAP = .16

    def update(self, point, now, size=0.):
        distance = max(.040,min(.065,.54*size)) if size else self.DISTANCE
        q = self.samples
        if q and (now-q[-1][0] > self.GAP or dist(point,q[-1][1]) > .20):
            self.clear()
            q = self.samples
        q.append((now, point))
        while now-q[0][0] > .48:
            q.popleft()
        if self.fired:
            # Ignore the return stroke. A brief pause anywhere rearms selection.
            recent = [(t,p) for t,p in q if now-t <= .22]
            if now-recent[0][0] >= .14 and all(dist(point,p)<.018 for _,p in recent):
                self.clear()
                self.samples.append((now,point))
            return 0

        # Evaluate recent starts so an initial vertical lift or a little
        # backtracking does not mask the horizontal stroke that follows.
        self.progress = 0.
        travel = 0.
        x,y = point
        prev = x
        for i,(stamp,(sx,sy)) in enumerate(reversed(q)):
            travel += abs(prev-sx)
            prev = sx
            dx = x-sx
            if abs(dx) < 1.25*abs(y-sy) or travel > 1.6*abs(dx):
                continue
            if abs(dx) > abs(self.progress)*distance:
                self.progress = max(-1.,min(1.,dx/distance))
            if i<2 or now-stamp<.045 or abs(dx)<distance:
                continue
            # Both ends need support. A single spike must not count on the
            # way out or act as a false starting point on the way back.
            sign = 1 if dx>0 else -1
            if (q[-2][1][0]-sx)*sign < .012 or (x-q[-i][1][0])*sign < .012:
                continue
            self.progress = 1 if dx>0 else -1
            self.fired = True
            return self.progress
        return 0


class AssemblyGrip:
    """Track the midpoint and tilt of a virtual handle between two fists."""
    def __init__(self):
        self.last_seen = -1.
        self.reset()

    def reset(self):
        self.filtered = None
        self.depth_samples = deque(maxlen=3)

    def update(self, hands, now, dt):
        self.last_seen = now
        a,b = sorted(hands,key=lambda h:h.x)
        if b.x-a.x < .075 or dist(xy(a),xy(b)) < .12:
            self.reset()
            return Action("rotate")
        # Relative size estimates push/pull. Equal changes in apparent
        # size cancel, and the initial ratio accounts for unequal hands.
        ratio = log(b.palm_size/a.palm_size) if min(a.palm_size,b.palm_size)>0 else 0.
        self.depth_samples.append(ratio)
        if len(self.depth_samples)==3:
            ratio = sorted(self.depth_samples)[1]
        target = ((a.x+b.x)/2, (a.y+b.y)/2, degrees(atan2(b.y-a.y,b.x-a.x)), ratio)
        if (self.filtered is None or dt > .16 or
                dist(target[:2],self.filtered[:2]) > .16 or
                abs(target[2]-self.filtered[2]) > 50 or abs(ratio-self.filtered[3]) > .55):
            self.started = now
            self.filtered = target
        if now-self.started < .075:
            self.filtered = target
            self.ratio0 = ratio
            self.anchor = target[:3]
            return Action("rotate")
        self.filtered = tuple(f+(v-f)*(1-exp(-dt/tau)) for f,v,tau in
                              zip(self.filtered,target,(.045,.045,.045,.095)))
        x,y,roll,ratio = self.filtered
        change = ratio-self.ratio0
        # A neutral zone keeps small landmark fluctuations out of yaw.
        x += .32*copysign(max(0.,abs(change)-.08),change)
        delta = tuple(v-u if abs(v-u)>=eps else 0. for v,u,eps in
                      zip((x,y,roll),self.anchor,(.005,.005,1.6)))
        self.anchor = tuple(u+d for u,d in zip(self.anchor,delta))
        return Action("rotate",*delta)


class DeskControls:
    """Only emit relative changes. Shadow a new pose briefly before moving."""

    def __init__(self, pinch=.32):
        self.pinch = pinch
        self.swipe = Swipe()
        self.grip = None
        self.brake_until = -1.
        self.brake_point = None
        self.quiet_since = None
        self.last_pair = -1.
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
        if self.grip is not None:
            self.grip.reset()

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
            self.swipe.clear()
            self.release_at = self.last = None
            self.labels = ("absent", "absent")
            return Action()
        dt = now-self.last if self.last is not None else 0.
        self.last = now
        # Both fists or edge-on palms can get the same handedness label.
        # Only these symmetric gestures can use position in place of side.
        by_side = {h.side: h for h in hands}
        if len(hands)==2 and len(by_side)==1:
            gap = abs(hands[0].x-hands[1].x)
            if ((gap > .035 and all(pose(h)=="prayer" for h in hands)) or
                    (gap > .12 and all(h.fist for h in hands))):
                by_side = dict(zip(("Left","Right"), sorted(hands,key=lambda h:h.x)))
        if (len(hands) != len(by_side) or set(by_side) - {"Left", "Right"} or
                any(not all(isfinite(v) for v in (h.x, h.y, h.angle, h.gap, h.palm_size, *(h.index or ()),
                                                   *(h.middle or ())))
                    for h in hands)):
            self._clear()
            self.swipe.clear()
            self.labels = ("?", "?")
            self.release_at = None
            return Action("unclear")
        left, right = by_side.get("Left"), by_side.get("Right")
        l, r = self.labels = tuple(pose(h, old == "pinch", self.pinch)
                                   for h, old in zip((left, right), self.labels))
        if l == "point":
            # Brake immediately. Keep the view lock unchanged, end the current
            # undo stroke and forget all anchors while the other hand moves.
            self._clear()
            self.swipe.clear()
            self.two_handed = False
            self.grip = None
            self.brake_until = now + .16
            self.brake_point = xy(right) if right else None
            self.quiet_since = None
            return Action("brake")
        if self.brake_until >= 0:
            # A missing brake hand and an intentional release look alike.
            # Wait for the moving hand to settle before arming a new stroke.
            if l=="absent" and right:
                if self.brake_point is None or dist(self.brake_point,xy(right)) > .012:
                    self.brake_point = xy(right)
                    self.quiet_since = now
                if self.quiet_since is None:
                    self.quiet_since = now
                if now-self.quiet_since < .12:
                    return Action("brake")
            if now < self.brake_until and l != "swipe":
                return Action("brake")
            self.brake_until = -1.
        # A pair of fists takes precedence over the single left-fist lock.
        # When a fist is lost, never fall through to orbit, lock or part edit.
        if l == r == "grip" and not self.wait_for_rest:
            if self.grip is None:
                self._clear()
                self.swipe.clear()
                self.two_handed = False
                self.grip = AssemblyGrip()
            return self.grip.update(hands,now,dt)
        if self.grip is not None:
            self.grip.reset()
            if now-self.grip.last_seen <= .20 and ("absent" in (l,r) or "grip" in (l,r)):
                return Action("rotate")
            if "grip" in (l,r):
                return Action("release")
            self.grip = None
        if l == "grip" and r != "grip":
            self.swipe.clear()
            return self._hold(now)
        if self.release_at is None:
            self.release_at = now
        if now-self.release_at >= .25:
            self.latched = False
        if self.wait_for_rest:
            self._clear()
            if r not in ("absent", "open", "rest", "prayer") or self.latched:
                return Action("release")
            self.wait_for_rest = False
        if l == "swipe":
            self._clear()
            step = self.swipe.update(swipe_point(left), now, left.palm_size)
            return Action("chosen" if self.swipe.fired else "choose", step=step)
        if self.swipe.samples:
            if now-self.swipe.samples[-1][0] <= Swipe.GAP:
                return Action("rest")
            self.swipe.clear()
        pair = l == r == "prayer" and abs(left.y-right.y) < .14
        if self.mode == "separate" and not pair and not self.locked:
            # Touching hands can merge in the camera. Hold the assembly and
            # reacquire from the new spacing without a jump or one-hand zoom.
            if now-self.last_pair <= .22:
                self.anchor = self.filtered = None
                return Action("separate")
            self._clear()
        if "prayer" in (l,r) and not pair:
            self._clear()
            return Action("palms")
        # An edit cannot turn into camera motion if the support hand drops.
        if r in ("rest", "open", "absent", "prayer"):
            self.two_handed = False
        elif l != "absent":
            self.two_handed = True
        elif self.two_handed:
            self._clear()
            self.wait_for_rest = True
            return Action("release")
        # Keep the gap reference even when opening crosses the pinch
        # threshold. A fully open hand can start a zoom-out stroke too.
        if l == "absent" and right and r not in ("point", "grip"):
            if r in ("pinch", "open") or right.fingers == "TI---" or self.mode == "zoom":
                r = "pinch"
                self.labels = l, r
        if pair:
            self.last_pair = now
            mode, target = "separate", (abs(left.x-right.x),)
        elif l == "open" and r in ("point", "grip"):
            mode = "move" if r == "point" else "turn"
            target = (right.index or xy(right)) if mode == "move" else (*xy(right), right.angle)
        elif l == "absent" and r in ("point", "pinch", "grip"):
            mode = {"point":"pan", "pinch":"zoom", "grip":"orbit"}[r]
            target = {"point": right.index or xy(right), "pinch": (min(1.7,right.gap),),
                      "grip": (*xy(right), right.angle)}[r]
        else:
            self._clear()
            return Action()
        if self.locked and mode in ("orbit", "pan", "zoom", "separate"):
            self._clear()
            return Action("locked")
        if mode != self.mode or self.anchor is None:
            self.mode, self.started = mode, now
            self.anchor = self.filtered = target
            return Action(mode)
        age = now-self.started
        if age < .075 and mode not in ("zoom","separate"):
            self.anchor = self.filtered = target
            return Action(mode)
        diff = [u-v for u, v in zip(target, self.filtered)]
        if len(diff) == 3:
            diff[2] = (diff[2]+180)%360-180
        # Both palms can move at once, so their combined travel can reach
        # twice the jump limit used for a single hand.
        jump_limit = .36 if mode == "separate" else .18
        if (mode != "zoom" and hypot(*diff[:2]) > jump_limit) or (len(diff)==3 and abs(diff[2]) > 55):
            self.anchor = self.filtered = target
            return Action(mode)
        # Suppress stationary jitter while preserving fast deliberate motion.
        speed = hypot(*diff[:2])/max(dt,.001)
        tau = .070 - .042*min(1.,speed/.9)
        alpha = 1-exp(-dt/tau)
        self.filtered = tuple(a+b*alpha for a, b in zip(self.filtered, diff))
        d = [u-v for u, v in zip(self.filtered, self.anchor)]
        threshold = {"zoom":.045, "separate":.008}.get(mode, .004)
        if hypot(*d[:2]) < threshold:
            d[:min(len(d), 2)] = [0.]*min(len(d), 2)
        if len(d)==3 and abs(d[2]) < 2.5:
            d[2] = 0.
        self.anchor = tuple(a+b for a, b in zip(self.anchor, d))
        if mode == "zoom":
            return Action(mode, y=max(-.16,min(.16, .22*d[0])))
        return Action(mode, *d)
