"""Standalone mechanical demonstration scene. All transforms are view-only."""
import math
import cv2
import numpy as np

INK = (28, 22, 17)
MINT = (187, 225, 98)
WHITE = (243, 242, 231)
GREY = (175, 162, 145)


def ring(x, y, profile, n=48, color=(207, 181, 142)):
    a = np.arange(n)*math.tau/n
    loops = [np.column_stack((x+r*np.cos(a), y+r*np.sin(a), np.full(n, z)))
             for r, z in profile]
    for i, loop in enumerate(loops):
        for j in range(n):
            yield np.array([loops[i-1][j-1], loops[i-1][j], loop[j], loop[j-1]]), color


def flange():
    yield from ring(0, 0, [(.35, -.23), (.96, -.23), (1, -.19), (1, .10),
                             (.96, .15), (.54, .15), (.54, .48), (.49, .53), (.35, .53)])
    for i in range(6):
        x, y = .75*math.cos(i*math.pi/3), .75*math.sin(i*math.pi/3)
        yield from ring(x, y, [(.055, .15), (.121, .15), (.121, .23),
                               (.11, .25), (.055, .25)], 6, (99, 189, 229))


def rotation(yaw, pitch, roll):
    """Compose rotations in screen space, with positive Y pointing down."""
    cy, sy = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cr, sr = math.cos(roll), math.sin(roll)
    return np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]]) @ np.array(
        [[cy, sy*sp, sy*cp], [0, cp, -sp], [-sy, cy*sp, cy*cp]])


class Demo:
    def __init__(self):
        self.faces, self.colors = map(np.array, zip(*flange()))
        # The flange stays fixed while each fastener lifts along the shaft.
        self.fasteners = self.colors[:, 0] == 99
        self.reset()

    def reset(self):
        self.orientation = rotation(-.42, .68, 0.)
        self.zoom = 1.
        self.roll = self.exploded = 0.
        self.offset = np.array([0., 0.])

    def move(self, motion):
        if motion.yaw or motion.pitch or motion.roll:
            step = rotation(math.radians(motion.yaw), -math.radians(motion.pitch),
                            math.radians(motion.roll))
            self.orientation = step @ self.orientation
        self.roll = (self.roll + motion.roll + 180) % 360 - 180
        self.exploded = np.clip(self.exploded + motion.spread, 0., 1.)
        if motion.spread < 0 and self.exploded < .035:
            self.exploded = 0.
        self.offset = np.clip(self.offset + [720*motion.dx, 720*motion.dy], -240, 240)
        self.zoom = np.clip(self.zoom*motion.zoom, .28, 3.2)

    def render(self, frame, points, mode, fps, hands=()):
        img = np.full((630, 1100, 3), INK, np.uint8)
        for i in range(0, 670, 32):
            cv2.line(img, (i, 66), (i, 570), (39, 32, 26))
            if i < 500:
                cv2.line(img, (0, 66+i), (670, 66+i), (39, 32, 26))
        rot = self.orientation
        faces = self.faces.copy()
        faces[self.fasteners, :, 2] += self.exploded*.95
        faces = faces @ rot.T
        normals = np.cross(faces[:, 1]-faces[:, 0], faces[:, 2]-faces[:, 1])
        normals /= np.linalg.norm(normals, axis=1)[:, None]
        light = .55 + .45*np.maximum(0, normals @ [-.42, -.55, .71])
        screen = (faces[:, :, :2]*185*self.zoom + [335, 330] + self.offset).astype(np.int32)
        for i in np.argsort(faces[:, :, 2].mean(axis=1)):
            cv2.fillConvexPoly(img, screen[i], tuple(self.colors[i]*light[i]), cv2.LINE_AA)
        img[:, 670:] = INK
        img[:66] = img[570:] = INK

        def label(x, y, msg, color=WHITE, size=.56):
            cv2.putText(img, msg, (x, y), cv2.FONT_HERSHEY_SIMPLEX, size, color, 1, cv2.LINE_AA)

        label(26, 42, "JARVIS   /   Hands 0.3", MINT, .78)
        label(693, 42, f"{frame.shape[1]} x {frame.shape[0]}     {fps:.0f} fps", GREY)
        preview = cv2.resize(frame, (384, 216))
        for hand in points:
            coords = [(int(p.x*384), int(p.y*216)) for p in hand]
            for chain in ((0,1,2,3,4), (0,5,6,7,8), (5,9,10,11,12),
                          (9,13,14,15,16), (13,17,18,19,20), (0,17)):
                cv2.polylines(preview, [np.int32([coords[j] for j in chain])], False, MINT, 2)
            if mode == "zoom":
                cv2.line(preview, coords[4], coords[8], (75, 205, 255), 2)
            if mode == "pan":
                cv2.circle(preview, coords[8], 10, (75, 205, 255), 2)
            for j, pt in enumerate(coords):
                cv2.circle(preview, pt, 5 if j in (4, 8) else 3, WHITE, -1)
        if mode == "rotate" and len(hands) == 2:
            centers = [(int(h.x*384), int(h.y*216*frame.shape[1]/frame.shape[0])) for h in hands]
            cv2.line(preview, *centers, (75, 205, 255), 2)
        img[66:282, 693:1077] = preview
        state = {"idle": "Show hand" if not hands else "Transition",
                 "zoom": "Zoom", "pan": "Pan", "roll": "Roll", "rotate": "Rotate assembly",
                 "hold": "Hold to lock", "resume": "Release to resume",
                 "locked": "View locked", "assembly": "Assembly", "paused": "Paused"}[mode]
        label(693, 321, state, (88, 203, 254) if mode=="locked" else MINT, .76)
        readout = "    ".join(f"{h.side}  {h.fingers}" for h in hands)
        if mode == "locked":
            readout = "Lower, then repeat lock to resume"
        if mode == "rotate":
            readout = "Move together or tilt the grip"
        if mode == "zoom" and hands:
            readout += f"    Gap {hands[0].gap:.2f}"
        label(693, 352, readout, GREY, .51)
        guide = (("zoom", "Pinch open / closed to zoom"),
                 ("pan", "Right index to pan"),
                 ("roll", "Thumb + index + middle to roll"),
                 ("assembly", "Spread or close open hands"),
                 ("rotate", "Two fists to rotate"),
                 ("locked", "Left index or both pinkies to lock"))
        for i, (key, msg) in enumerate(guide):
            label(693, 391+i*32, msg, MINT if mode == key else WHITE, .52)
        label(24, 605, f"Zoom {self.zoom:.2f}x      Roll {self.roll:+.0f} deg      Exploded {self.exploded:.0%}", WHITE)
        label(693, 605, "R  Reset      Space  Pause      Q  Quit", GREY, .52)
        return img
