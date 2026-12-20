"""Version 3 compatibility projection. Unsupported edits are inert."""
from math import degrees, exp
from .gestures import Motion


def legacy(action, locked):
    def limit(v, bound):
        return max(-bound,min(bound,v))
    if locked:
        return Motion("locked")
    if action.name in ("brake","lost","disabled","unclear","release","locking"):
        return Motion("hold")
    if action.name=="pan":
        return Motion("pan",dx=limit(action.x,.1),dy=limit(action.y,.1))
    if action.name=="zoom":
        return Motion("zoom",zoom=exp(limit(4*action.y,.65)))
    if action.name=="separate":
        return Motion("assembly",spread=limit(2.6*action.x,.35))
    if action.name in ("orbit","rotate"):
        return Motion("rotate",yaw=limit(degrees(action.x*4.6),20),
                      pitch=limit(degrees(action.y*4.6),20),roll=limit(action.twist,20))
    return Motion()
