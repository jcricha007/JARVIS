"""Display-only assembly for the desk trial. All part poses are parent-relative."""
import math
import numpy as np
from .demo import ring, rotation


def transform(r=None, t=None):
    m = np.eye(4)
    if r is not None:
        m[:3, :3] = r
    if t is not None:
        m[:3, 3] = t
    return m


class Node:
    def __init__(self, name, parent, faces=(), z=0., travel=0.):
        self.name, self.parent = name, parent
        self.z, self.travel = z, travel
        self.local = np.eye(4)
        if faces:
            self.vertices, self.colors = map(np.asarray, zip(*faces))
        else:
            self.vertices = self.colors = None

    def belongs(self, owner):
        return self is owner or (self.parent is not None and self.parent.belongs(owner))

    def base(self, spread):
        parent = self.parent.world(spread) if self.parent else np.eye(4)
        return parent @ transform(t=[0., 0., self.z+self.travel*spread])

    def world(self, spread):
        return self.base(spread) @ self.local


def coupling():
    root = Node("Full assembly", None)
    body = Node("Housing", root, ring(0,0,[(.32,-.21),(.96,-.21),(1,-.17),
                (1,.09),(.95,.13),(.32,.13)], 48, (181,146,106)))
    cap = Node("Cover assembly", root, z=.13, travel=.65)
    plate = Node("Cover plate", cap, ring(0,0,[(.32,0.),(.94,0.),(.94,.09),
                 (.9,.13),(.32,.13)], 48, (220,195,155)))
    collar = Node("Hub", cap, ring(0,0,[(.32,0.),(.52,0.),(.52,.24),
                  (.48,.28),(.32,.28)], 44, (179,148,118)), z=.13, travel=.25)
    bolts = Node("Fastener set", cap, z=.13, travel=.55)
    nodes = [root, body, cap, plate, collar, bolts]
    for i in range(4):
        a = i*math.pi/2+.3
        # Mesh is centered at the bolt origin so each bolt turns about itself.
        bolt = Node(f"Bolt {i+1}", bolts, ring(0,0,[(.052,-.21),(.073,-.21),
                    (.073,0.),(.126,0.),(.126,.10),(.108,.12),(.052,.12)],
                    6, (90,181,235)))
        bolt.local[:2,3] = [.74*math.cos(a), .74*math.sin(a)]
        nodes.append(bolt)
    return nodes


class Scene:
    def __init__(self):
        self.nodes = coupling()
        self.selected = 0
        self.spread = .38
        self.camera = rotation(-.44, .72, 0.)
        self.pan = np.zeros(2)
        self.scale = 1.
        self.history = []
        self.active = None

    @property
    def target(self):
        return self.nodes[self.selected]

    def snapshot(self):
        return (self.camera.copy(), self.pan.copy(), self.scale, self.spread,
                [n.local.copy() for n in self.nodes])

    def undo(self):
        self.active = None
        if self.history:
            self.camera, self.pan, self.scale, self.spread, poses = self.history.pop()
            for node, pose in zip(self.nodes, poses):
                node.local = pose

    def apply(self, action):
        name = action.name
        if action.step:
            self.selected = (self.selected+action.step) % len(self.nodes)
        if name != self.active:
            self.active = None
        if name not in ("orbit","pan","zoom","turn","move","separate"):
            return
        if not (action.x or action.y or action.twist):
            return
        if self.active is None:
            self.history = self.history[-39:] + [self.snapshot()]
            self.active = name
        xy = np.array([action.x, action.y])
        r = rotation(action.x*4.6, -action.y*4.6, math.radians(action.twist))
        if name == "zoom":
            self.scale = float(np.clip(self.scale*math.exp(4*action.y), .3, 3.5))
        elif name == "pan":
            self.pan = np.clip(self.pan+850*xy, -275., 275.)
        elif name == "orbit":
            self.camera = r @ self.camera
        elif name == "separate":
            self.spread = float(np.clip(self.spread+2.6*action.x, 0., 1.))
        else:
            node = self.target
            basis = self.camera @ node.base(self.spread)[:3, :3]
            if name == "turn":
                node.local[:3,:3] = basis.T @ r @ basis @ node.local[:3,:3]
            else:
                node.local[:3,3] += basis.T @ np.r_[xy,0.] * (850/(205*self.scale))

    def faces(self):
        blocks, colors = [], []
        for node in self.nodes:
            if node.vertices is None:
                continue
            pose = node.world(self.spread)
            world = node.vertices @ pose[:3,:3].T + pose[:3,3]
            blocks.append(world @ self.camera.T)
            tint = node.colors
            if self.selected and node.belongs(self.target):
                tint = .20*tint + .80*np.array([163.,247.,70.])
            colors.append(tint)
        return np.concatenate(blocks), np.concatenate(colors)
