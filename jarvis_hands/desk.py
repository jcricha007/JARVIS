"""Run python -m jarvis_hands.desk for the independent interaction trial."""
import argparse
import os
from pathlib import Path
import time

import cv2
import numpy as np

from queue import Empty

from .desk_controls import DeskControls
from .session import Session
from .desk_camera import Pipeline, Rate, Mirror
from .desk_scene import Scene

BG, PANEL = (27,22,18), (40,33,28)
INK, DIM = (247,244,239), (183,170,155)
GREEN, AMBER = (161,232,125), (94,194,250)


# Footer toggles are also accessible from the keyboard.
TOGGLES = ((704,1010,"Reverse controls","c"), (1020,1264,"Mirror","m"))

def frame_image(scene, controls, action, frame, hands, fps, camera_fps=0., cache=None,
                mirror=Mirror(), save_failed=False):
    img = np.full((720,1280,3), BG, np.uint8)
    img[70:660,:248] = PANEL
    img[70:660,912:] = PANEL
    view = img[70:660,248:912]
    if cache is not None and "view" in cache:
        view[:] = cache["view"]
    else:
        for i in range(0,664,32):
            cv2.line(view,(i,0),(i,590),(38,31,25))
            cv2.line(view,(0,i),(664,i),(38,31,25))
        faces, tint = scene.faces()
        n = np.cross(faces[:,1]-faces[:,0], faces[:,2]-faces[:,1])
        n /= np.maximum(np.linalg.norm(n,axis=1)[:,None],1e-12)
        light = .55+.45*np.maximum(0,n @ [-.42,-.55,.71])
        pixels = (faces[:,:,:2]*205*scene.scale+[340,345]+scene.pan).astype(np.int32)
        colors = (tint*light[:,None]).astype(np.uint8).tolist()
        for i in np.argsort(faces[:,:,2].mean(axis=1)):
            cv2.fillConvexPoly(view,pixels[i],colors[i],cv2.LINE_AA)

        if cache is not None:
            cache["view"] = view.copy()

    def label(x,y,text,color=INK,size=.53):
        cv2.putText(img,text,(x,y),cv2.FONT_HERSHEY_SIMPLEX,size,color,1,cv2.LINE_AA)

    label(22,44,"JARVIS   /   Desk 0.9",GREEN,.68)
    label(324,43,"Camera locked" if controls.locked else "Camera free",
          AMBER if controls.locked else DIM,.58)
    label(588,43,f"Zoom {scene.scale:.2f}x     Exploded {scene.spread:.0%}")
    label(926,43,f"Camera {camera_fps:.0f}   /   Tracking {fps:.0f} fps",DIM,.53)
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
    if action.name in ("choose","chosen"):
        cv2.line(img,(22,557),(226,557),DIM,2)
        cv2.line(img,(124,557),(124+round(102*controls.swipe.progress),557),GREEN,6)
    label(18,591,"Left two-finger swipe",DIM,.51)
    label(18,622,"< Prev         Next >",DIM,.52)
    h,w = frame.shape[:2]
    preview = cv2.resize(frame,(324,182))
    rotating = action.name=="rotate"
    held = rotating and controls.grip is not None and controls.grip.filtered is not None
    if len(hands)==2 and (held or (action.name=="separate" and controls.anchor is not None)):
        points = [(int(324*hand.x),int(182*hand.y*w/h)) for hand in hands]
        cv2.line(preview,*points,AMBER if held else GREEN,2,cv2.LINE_AA)
        if held:
            center = tuple((a+b)//2 for a,b in zip(*points))
            cv2.circle(preview,center,6,AMBER,2,cv2.LINE_AA)
    for hand in hands:
        x,y = int(324*hand.x), int(182*hand.y*w/h)
        cv2.circle(preview,(x,y),7,GREEN,-1)
        cv2.putText(preview,hand.side[:1],(x+10,y+5),cv2.FONT_HERSHEY_SIMPLEX,.6,INK,2)
        tips = []
        if hand.side=="Left" and controls.labels[0]=="swipe":
            tips = [hand.index,hand.middle]
        elif hand.pointing or (hand.side=="Left" and controls.labels[0]=="point"):
            tips = [hand.index]
        for tip in tips:
            if tip:
                cv2.circle(preview,(int(324*tip[0]),int(182*tip[1]*w/h)),6,AMBER,2)
    img[91:273,934:1258] = preview
    l,r = controls.labels
    label(934,301,f"L  {l}     R  {r}",DIM)
    name = action.name
    labels = {"locking":"Hold to toggle lock", "release":"Relax hands", "rest":"Ready",
              "locked":"Camera locked", "choose":"Swipe to select", "chosen":"Selected",
              "move":"Move", "turn":"Turn", "pan":"Pan view", "orbit":"Rotate view",
              "zoom":"Zoom", "brake":"Paused", "palms":"Align upright palms",
              "gap":"Reacquiring", "lost":"Tracking lost", "disabled":"Disabled", "unclear":"Show both palms"}
    if name=="separate":
        labels[name] = "Spread or close" if controls.anchor is not None else "Show both palms"
    if rotating:
        labels[name] = "Rotate assembly" if held else "Hold fists apart"
    label(934,346,labels[name],AMBER if name=="brake" else GREEN,.69)
    if name=="brake":
        cv2.rectangle(img,(432,84),(727,121),BG,-1)
        label(451,109,"PAUSED    Left index brake",AMBER,.57)
    if save_failed:
        label(270,646,"Controls changed for this session only",AMBER)
    label(934,378,"Target   "+("Full assembly" if rotating else scene.target.name))
    guide = (("pan","Right index to pan"),("orbit","Right fist to drag and twist"),
             ("zoom","Open / close pinch to zoom"),("separate","Prayer hands to explode"),
             ("rotate","Two fists to rotate assembly"),
             ("move","Left palm + index to move"),("turn","Left palm + fist to turn"),
             ("brake","Left index to pause"),("locking","Left fist to toggle lock"))
    for i,(key,text) in enumerate(guide):
        label(934,410+29*i,text,GREEN if key==name else INK,.51)
    label(20,698,"Z   Undo       R   Reset       Space   Lock camera       Q   Quit",DIM,.55)
    for (x,end,title,key),on in zip(TOGGLES,(mirror.swap,mirror.reflect)):
        img[670:712,x:end] = (61,73,38) if on else PANEL
        label(x+15,697,f"{title}  [{key.upper()}]   {'ON' if on else 'OFF'}",GREEN if on else INK,.53)
    return img


def main(argv=None):
    path = Path(os.environ.get("LOCALAPPDATA") or Path.home()/".cache")/"JARVIS"/"camera.txt"
    parser = argparse.ArgumentParser()
    parser.add_argument("--camera",type=int,default=int(path.read_text().strip()) if path.exists() else 0)
    parser.add_argument("--calibrate",action="store_true",help=argparse.SUPPRESS)  # Old launch commands
    args = parser.parse_args(argv)
    from .vision import camera, detector, detect
    settings = path.parent / f"desk-direction-{args.camera}.json"
    mirror = Mirror.load(settings) or Mirror()
    save_failed = False
    clicked = None
    def mouse(event,x,y,flags,param):
        nonlocal clicked
        if event == cv2.EVENT_LBUTTONDOWN and 670<=y<712:
            clicked = next((ord(k) for start,end,_,k in TOGGLES if start<=x<end),None)

    controls, scene, cache = DeskControls(), Scene(), {}
    session = Session(mirror)
    name = "JARVIS Desk"
    rate = Rate()
    with detector() as engine:
        try:
            cv2.namedWindow(name,cv2.WINDOW_AUTOSIZE)
            cv2.setMouseCallback(name,mouse)
            cap = camera(args.camera,1280,mjpg=True)
            with Pipeline(cap,engine,detect) as pipe:
                last_result = time.monotonic()
                while True:
                    try:
                        sample = pipe.results.get(timeout=.009)
                    except Empty:
                        sample = None
                        if time.monotonic()-last_result > 6:
                            raise RuntimeError("Camera stalled. Reconnect it and retry.")
                    if isinstance(sample,Exception):
                        raise sample
                    if sample is not None:
                        frame,raw,now,cam_rate = sample
                        last_result = time.monotonic()
                        fps = rate.tick(last_result)
                        session.controls = controls
                        session.mirror = mirror
                        action = session.update(raw,now,last_result,scene.scale)
                        controls,hands = session.controls,session.hands
                        if mirror.reflect:
                            frame = cv2.flip(frame,1)
                        if action.x or action.y or action.twist or action.step:
                            cache.clear()
                        scene.apply(action)
                        image = frame_image(scene,controls,action,frame,hands,fps,cam_rate,
                                            cache,mirror,save_failed)
                        cv2.imshow(name,image)
                        if cv2.getWindowProperty(name,cv2.WND_PROP_VISIBLE)<1:
                            break
                    key = cv2.waitKey(1)&255
                    if key in (27,ord("q")):
                        break
                    if clicked is not None:
                        key,clicked = clicked,None
                    if chr(key).lower() in ("c","h","m"):
                        flip = chr(key).lower()=="m"
                        mirror = Mirror(mirror.reflect ^ flip, mirror.swap ^ (not flip))
                        try:
                            mirror.save(settings)
                            save_failed = False
                        except OSError:
                            save_failed = True
                        lock = controls.locked
                        controls = DeskControls()
                        controls.locked = lock
                        controls.wait_for_rest = True
                        scene.active = None
                        continue
                    if key == ord("r"):
                        controls, scene = DeskControls(),Scene()
                    if key == ord("z"):
                        scene.undo()
                    if key == 32:
                        controls.locked = not controls.locked
                    if key in (32,ord("r"),ord("z")):
                        controls.wait_for_rest = True
                        cache.clear()
        finally:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
