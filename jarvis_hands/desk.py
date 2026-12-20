"""Run python -m jarvis_hands.desk for the independent interaction trial."""
import argparse
import os
from pathlib import Path
import time

import cv2
import numpy as np

from .desk_controls import DeskControls
from .desk_scene import Scene

BG, PANEL = (27,22,18), (40,33,28)
INK, DIM = (247,244,239), (183,170,155)
GREEN, AMBER = (161,232,125), (94,194,250)


def frame_image(scene, controls, action, frame, hands, fps):
    img = np.full((720,1280,3), BG, np.uint8)
    img[70:660,:248] = PANEL
    img[70:660,912:] = PANEL
    view = img[70:660,248:912]
    for i in range(0,664,32):
        cv2.line(view,(i,0),(i,590),(38,31,25))
        cv2.line(view,(0,i),(664,i),(38,31,25))
    faces, tint = scene.faces()
    n = np.cross(faces[:,1]-faces[:,0], faces[:,2]-faces[:,1])
    n /= np.maximum(np.linalg.norm(n,axis=1)[:,None],1e-12)
    light = .55+.45*np.maximum(0,n @ [-.42,-.55,.71])
    pixels = (faces[:,:,:2]*205*scene.scale+[340,345]+scene.pan).astype(np.int32)
    for i in np.argsort(faces[:,:,2].mean(axis=1)):
        cv2.fillConvexPoly(view,pixels[i],tuple(tint[i]*light[i]),cv2.LINE_AA)

    def label(x,y,text,color=INK,size=.53):
        cv2.putText(img,text,(x,y),cv2.FONT_HERSHEY_SIMPLEX,size,color,1,cv2.LINE_AA)

    label(22,44,"JARVIS   /   Desk trial",GREEN,.68)
    label(324,43,"Camera locked" if controls.locked else "Camera free",
          AMBER if controls.locked else DIM,.58)
    label(588,43,f"Zoom {scene.scale:.2f}x     Exploded {scene.spread:.0%}")
    label(940,43,f"Hands   {len(hands)}      {fps:.0f} fps",DIM)
    label(18,111,"ASSEMBLY",DIM,.50)
    for i,node in enumerate(scene.nodes):
        depth, cur = 0, node
        while cur.parent:
            cur,depth = cur.parent,depth+1
        y = 155+i*43
        selected = scene.selected==i
        if selected:
            img[y-25:y+11,8:240] = (61,73,38)
            img[y-25:y+11,8:11] = GREEN
        label(20+15*depth,y,node.name,GREEN if selected else INK,.51)
    label(18,598,"Left index swipe",DIM)
    label(18,626,"Previous / next part",DIM)
    h,w = frame.shape[:2]
    preview = cv2.resize(frame,(324,182))
    for hand in hands:
        x,y = int(324*hand.x), int(182*hand.y*w/h)
        cv2.circle(preview,(x,y),7,GREEN,-1)
        cv2.putText(preview,hand.side[:1],(x+10,y+5),cv2.FONT_HERSHEY_SIMPLEX,.6,INK,2)
    img[91:273,934:1258] = preview
    l,r = controls.labels
    label(934,301,f"L  {l}     R  {r}",DIM)
    name = action.name
    labels = {"locking":"Hold to toggle lock", "release":"Relax hands", "rest":"Ready",
              "locked":"Camera locked", "choose":"Swipe to select", "chosen":"Selected",
              "move":"Move", "turn":"Turn", "pan":"Pan view", "orbit":"Rotate view",
              "zoom":"Zoom", "separate":"Adjust spacing", "unclear":"Show both palms"}
    label(934,346,labels[name],GREEN,.69)
    label(934,378,"Target   "+scene.target.name)
    guide = (("pan","Pinch and drag to pan"),("orbit","Fist: drag and twist"),
             ("zoom","Index up / down to zoom"),("separate","Two pinches to separate"),
             ("move","Left palm + pinch to move"),("turn","Left palm + fist to turn"),
             ("locking","Left fist to toggle lock"))
    for i,(key,text) in enumerate(guide):
        label(934,422+34*i,text,GREEN if key==name else INK,.51)
    label(20,698,"Z   Undo       R   Reset       Space   Lock camera       Q   Quit",DIM,.55)
    label(913,698,"Relax to stop or switch gestures",DIM,.51)
    return img


def main():
    path = Path(os.environ.get("LOCALAPPDATA") or Path.home()/".cache")/"JARVIS"/"camera.txt"
    parser = argparse.ArgumentParser()
    parser.add_argument("--camera",type=int,default=int(path.read_text().strip()) if path.exists() else 0)
    args = parser.parse_args()
    from .vision import camera, detector, detect
    controls, scene = DeskControls(), Scene()
    name = "JARVIS Desk"
    with detector() as engine:
        cap = camera(args.camera,1280)
        try:
            stamp, prev, fps = -1,time.monotonic(),0.
            while True:
                ok, frame = cap.read()
                if not ok:
                    raise RuntimeError("No image from camera. Close other camera apps.")
                frame = cv2.flip(frame,1)
                now = time.monotonic()
                stamp = max(stamp+1,int(1000*now))
                hands, _ = detect(engine,frame,stamp)
                action = controls.update(hands,now)
                scene.apply(action)
                fps, prev = .85*fps+.15/max(.001,now-prev),now
                cv2.imshow(name,frame_image(scene,controls,action,frame,hands,fps))
                key = cv2.waitKey(1)&255
                if key in (27,ord("q")) or cv2.getWindowProperty(name,cv2.WND_PROP_VISIBLE)<1:
                    break
                if key == ord("r"):
                    controls, scene = DeskControls(),Scene()
                if key == ord("z"):
                    scene.undo()
                if key == 32:
                    controls.locked = not controls.locked
                if key in (32,ord("r"),ord("z")):
                    controls.wait_for_rest = True
        finally:
            cap.release()
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
