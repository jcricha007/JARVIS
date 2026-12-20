"""Run python -m jarvis_hands.desk for the independent interaction trial."""
import argparse
import os
from pathlib import Path
import time

import cv2
import numpy as np

from queue import Empty

from .desk_controls import DeskControls
from .desk_setup import SetupScreen
from .desk_camera import Pipeline, Rate, Mirror, Calibrate
from .desk_scene import Scene

BG, PANEL = (27,22,18), (40,33,28)
INK, DIM = (247,244,239), (183,170,155)
GREEN, AMBER = (161,232,125), (94,194,250)


def frame_image(scene, controls, action, frame, hands, fps, camera_fps=0., cache=None):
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

    label(22,44,"JARVIS   /   Desk 0.6",GREEN,.68)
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
    label(18,598,"Left index swipe",DIM)
    label(18,626,"Previous / next part",DIM)
    h,w = frame.shape[:2]
    preview = cv2.resize(frame,(324,182))
    for hand in hands:
        x,y = int(324*hand.x), int(182*hand.y*w/h)
        cv2.circle(preview,(x,y),7,GREEN,-1)
        cv2.putText(preview,hand.side[:1],(x+10,y+5),cv2.FONT_HERSHEY_SIMPLEX,.6,INK,2)
        if hand.index and (hand.pointing or action.name in ("choose","pan","move")):
            tip = (int(324*hand.index[0]),int(182*hand.index[1]*w/h))
            cv2.circle(preview,tip,7,AMBER,2)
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
    guide = (("pan","Right index to pan"),("orbit","Fist: drag and twist"),
             ("zoom","Open / close pinch to zoom"),("separate","Two pinches to separate"),
             ("move","Left palm + index to move"),("turn","Left palm + fist to turn"),
             ("locking","Left fist to toggle lock"))
    for i,(key,text) in enumerate(guide):
        label(934,422+34*i,text,GREEN if key==name else INK,.51)
    label(20,698,"Z   Undo       R   Reset       Space   Lock camera       Q   Quit",DIM,.55)
    label(890,698,"C   Calibrate     M   Mirror     H   Hands",DIM,.51)
    return img


def main():
    path = Path(os.environ.get("LOCALAPPDATA") or Path.home()/".cache")/"JARVIS"/"camera.txt"
    parser = argparse.ArgumentParser()
    parser.add_argument("--camera",type=int,default=int(path.read_text().strip()) if path.exists() else 0)
    parser.add_argument("--calibrate",action="store_true",help="Reopen hand setup for this camera")
    args = parser.parse_args()
    from .vision import camera, detector, detect
    settings = path.parent / f"desk-direction-{args.camera}.json"
    mirror = Mirror.load(settings)
    calibrated = mirror is not None
    mirror = mirror or Mirror.load(settings,legacy=True) or Mirror()
    calibration = Calibrate(mirror) if args.calibrate or not calibrated else None
    setup = SetupScreen()
    controls, scene, cache = DeskControls(), Scene(), {}
    name = "JARVIS Desk"
    rate = Rate()
    with detector() as engine:
        try:
            cv2.namedWindow(name,cv2.WINDOW_AUTOSIZE)
            cv2.setMouseCallback(name,setup.mouse)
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
                        fresh = last_result-now < .20
                        if calibration is not None:
                            calibration.observe(raw,now,frame,received=last_result)
                            image = setup.render(calibration,frame,raw,args.camera,fps,last_result-now)
                        else:
                            hands = [mirror.hand(h) for h in raw]
                            action = controls.update(hands if fresh else [], now)
                            if mirror.reflect:
                                frame = cv2.flip(frame,1)
                            if action.x or action.y or action.twist or action.step:
                                cache.clear()
                            scene.apply(action)
                            image = frame_image(scene,controls,action,frame,hands,fps,cam_rate,cache)
                        cv2.imshow(name,image)
                        if cv2.getWindowProperty(name,cv2.WND_PROP_VISIBLE)<1:
                            break
                    key = setup.key(cv2.waitKey(1)&255)
                    if key == ord("q") or (key == 27 and calibration is None):
                        break
                    if key == ord("c"):
                        calibration = Calibrate(mirror)
                        setup.buttons.clear()
                        continue
                    if calibration is not None:
                        if key == 32:
                            calibration.freeze(time.monotonic())
                            continue
                        if key in (ord("l"),ord("r"),ord("L"),ord("R")):
                            calibration.assign("Left" if chr(key).lower()=="l" else "Right")
                            continue
                        if key == ord("m") and calibration.stage=="review":
                            calibration.reflect = not calibration.reflect
                            continue
                        if key in (10,13) and calibration.stage=="review":
                            try:
                                mirror = calibration.save(settings)
                                calibrated = True
                            except OSError:
                                calibration.message = "Save failed. Check folder permissions."
                                continue
                        elif key != 27:
                            continue
                        calibration = None
                        setup.buttons.clear()
                        lock = controls.locked
                        controls = DeskControls()
                        controls.locked = lock
                        controls.wait_for_rest = True
                        scene.active = None
                        continue
                    if key in (ord("m"),ord("h")):
                        mirror = Mirror(mirror.reflect ^ (key==ord("m")),mirror.swap ^ (key==ord("h")))
                        if calibrated:
                            mirror.save(settings)
                        lock = controls.locked
                        controls = DeskControls()
                        controls.locked = lock
                        controls.wait_for_rest = True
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
