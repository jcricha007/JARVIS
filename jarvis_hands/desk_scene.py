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
        self.isolated = False
        self.original = [node.local.copy() for node in self.nodes]
        self.history = []
        self.future = []
        self.active = None

    @property
    def target(self):
        return self.nodes[self.selected]

    def snapshot(self):
        return (self.camera.copy(), self.pan.copy(), self.scale, self.spread,
                [n.local.copy() for n in self.nodes], self.isolated, self.selected)

    def _remember(self, mode=None):
        self.history = self.history[-39:] + [self.snapshot()]
        self.future.clear()
        self.active = mode

    def _restore(self, source, destination):
        self.active = None
        if source:
            destination.append(self.snapshot())
            (self.camera,self.pan,self.scale,self.spread,poses,
             self.isolated,self.selected) = source.pop()
            for node, pose in zip(self.nodes, poses):
                node.local = pose

    def undo(self):
        self._restore(self.history,self.future)

    def redo(self):
        self._restore(self.future,self.history)

    def _frame(self, target):
        blocks=[]
        for node in self.nodes:
            if node.vertices is not None and node.belongs(target):
                t=node.world(self.spread)
                blocks.append((node.vertices.reshape(-1,3) @ t[:3,:3].T+t[:3,3]) @ self.camera.T)
        xy=np.concatenate(blocks)[:,:2]
        lo,hi=xy.min(axis=0),xy.max(axis=0)
        self.scale=float(np.clip(510/(205*max(1e-6,max(hi-lo))),.05,12.))
        self.pan=-(lo+hi)*(.5*205*self.scale)

    def command(self, name):
        if name in ("undo","redo"):
            return getattr(self,name)()
        views={"front":(0,0,0),"top":(0,math.pi/2,0),"side":(-math.pi/2,0,0),
               "iso":(-.44,.72,0)}
        if name not in {"focus","fit","isolate","restore","reset",*views}:
            raise ValueError("Unknown scene command")
        self._remember()
        if name=="reset":
            self.__init__()
            return
        if name=="restore":
            for node,pose in zip(self.nodes,self.original):
                node.local=pose.copy()
            self.isolated=False
            self.spread=0.
        if name=="fit":
            self.isolated=False
        if name=="isolate":
            self.isolated=not self.isolated
        if name in views:
            self.camera=rotation(*views[name])
        self._frame(self.target if self.isolated or name=="focus" else self.nodes[0])

    def select(self, index):
        self.active = None
        self.selected = index % len(self.nodes)
        if self.isolated:
            self._frame(self.target)

    def _start_rotation(self):
        # Measure the displayed assembly in root coordinates. Include the
        # current explosion offsets and edits, independent of selection.
        self.start_pose = self.nodes[0].local.copy()
        inv = np.linalg.inv(self.start_pose)
        blocks = []
        for node in self.nodes:
            if node.vertices is not None:
                pose = inv @ node.world(self.spread)
                blocks.append(node.vertices.reshape(-1,3) @ pose[:3,:3].T + pose[:3,3])
        vertices = np.concatenate(blocks)
        center = (vertices.min(axis=0)+vertices.max(axis=0))*.5
        self.pivot = self.start_pose[:3,:3] @ center + self.start_pose[:3,3]
        self.angles = np.zeros(3)

    def _rotate_assembly(self, action):
        # Rebuild relative to the starting pose, so retracing the same
        # hand motion restores the orientation even after compound turns.
        self.angles += [action.x*4.6,-action.y*4.6,math.radians(action.twist)]
        r = self.camera.T @ rotation(*self.angles) @ self.camera
        root = self.nodes[0].local
        root[:3,:3] = r @ self.start_pose[:3,:3]
        root[:3,3] = self.pivot + r @ (self.start_pose[:3,3]-self.pivot)

    def apply(self, action):
        name = action.name
        if name=="gap":
            return
        if action.step:
            self.select(self.selected+action.step)
        if name != self.active:
            self.active = None
        if name not in ("orbit","pan","zoom","turn","move","separate","rotate"):
            return
        if not (action.x or action.y or action.twist):
            return
        if self.active is None:
            self._remember(name)
            if name == "rotate":
                self._start_rotation()
        if name == "rotate":
            self._rotate_assembly(action)
            return
        xy = np.array([action.x, action.y])
        r = rotation(action.x*4.6, -action.y*4.6, math.radians(action.twist))
        if name == "zoom":
            old=self.scale
            self.scale = float(np.clip(self.scale*math.exp(4*action.y), .05, 12.))
            self.pan *= self.scale/old
        elif name == "pan":
            self.pan = np.clip(self.pan+850*xy, -1.e5, 1.e5)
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
            if node.vertices is None or (self.isolated and not node.belongs(self.target)):
                continue
            pose = node.world(self.spread)
            world = node.vertices @ pose[:3,:3].T + pose[:3,3]
            blocks.append(world @ self.camera.T)
            tint = node.colors
            if self.selected and node.belongs(self.target):
                tint = .20*tint + .80*np.array([163.,247.,70.])
            colors.append(tint)
        return np.concatenate(blocks), np.concatenate(colors)
