"""Hand assignment screen. Camera samples stay in memory only."""
import cv2
import numpy as np

BG, PANEL = (27,22,18), (43,36,30)
WHITE, DIM = (247,244,239), (190,180,166)
GREEN, AMBER = (161,232,125), (94,194,250)


class SetupScreen:
    def __init__(self):
        self.buttons = []
        self.clicked = None

    def mouse(self,event,x,y,flags,param):
        if event == cv2.EVENT_LBUTTONDOWN:
            self.clicked = next((key for x0,y0,w,h,key in self.buttons
                                 if x0<=x<x0+w and y0<=y<y0+h),None)

    def key(self, raw):
        click,self.clicked = self.clicked,None
        return click if click is not None else raw

    def render(self, setup, frame, hands, camera, fps=0., age=0.):
        self.buttons.clear()
        img = np.full((720,1280,3),BG,np.uint8)
        def label(x,y,msg,color=WHITE,size=.60):
            cv2.putText(img,msg,(x,y),cv2.FONT_HERSHEY_SIMPLEX,size,color,1,cv2.LINE_AA)

        def button(x,y,w,text,key,primary=False):
            self.buttons.append((x,y,w,56,key))
            img[y:y+56,x:x+w] = GREEN if primary else PANEL
            tw = cv2.getTextSize(text,cv2.FONT_HERSHEY_SIMPLEX,.61,1)[0][0]
            label(x+(w-tw)//2,y+35,text,BG if primary else WHITE,.61)

        label(44,54,"JARVIS   /   Hand setup 0.6",GREEN,.76)
        label(1066,54,f"Camera {camera}",DIM)
        review = setup.stage=="review"
        ready = setup.stage=="assign"
        first = not setup.bindings
        title = {"capture":"Show one hand",
                 "assign":"Which hand is this?", "clear":"Lower your hand",
                 "review":"Check your controls"}[setup.stage]
        if setup.stage=="capture" and not first:
            title = f"Show your {setup.remaining.lower()} hand"
        label(44,133,title,WHITE,1.06)
        if ready:
            _,frame,hand = setup.snapshot
            hands = [hand]
        if setup.reflect:
            frame = cv2.flip(frame,1)
        img[172:568,44:748] = cv2.resize(frame,(704,396))
        for h in hands:
            h = setup.preview.hand(h)
            x = 44+int(704*h.x)
            y = 172+int(396*h.y*frame.shape[1]/frame.shape[0])
            eligible = ready or review or setup.can_capture
            cv2.circle(img,(x,y),10,GREEN if eligible else AMBER,-1)
            if review:
                x,y = max(46,min(x-57,630)),max(174,min(y-68,526))
                img[y:y+40,x:x+114] = BG
                label(x+17,y+28,h.side,GREEN,.73)
        if ready:
            label(44,606,"Hand captured. You can lower it now.",GREEN)
        else:
            label(44,606,f"{len(hands)} detected    /    {fps:.0f} fps    /    {age*1000:.0f} ms delay",DIM,.55)
        label(789,193,"Review" if review else "Hand 1 of 2" if first or setup.stage=="clear" else "Hand 2 of 2",GREEN,.70)
        x = 789
        for side in ("Left","Right"):
            done = side in setup.bindings.values()
            label(x,236,side+(" assigned" if done else " pending"),GREEN if done else DIM,.54)
            x+=213
        if ready:
            label(789,311,"Choose the hand you raised." if first else "Confirm the second hand.")
            label(789,347,"Ignore where it is on screen.",DIM)
            for i,side in enumerate(("Left","Right")):
                if side not in setup.bindings.values():
                    button(789+218*i,413,202,side+"   ["+side[0]+"]",ord(side[0].lower()),True)
        elif review:
            label(789,297,"Raise each hand to check its label.")
            label(789,333,"Move right. If the preview moves")
            label(789,366,"left, use Mirror.",DIM)
            button(789,405,420,"Mirror motion   [M]",ord("m"))
            button(789,485,420,"Save and continue   [Enter]",13,True)
            if setup.message:
                label(789,577,setup.message,AMBER,.52)
        elif setup.stage == "clear":
            label(789,314,"Take both hands out of view.")
            label(789,353,"Wait for the next prompt.",DIM)
        else:
            label(789,305,"Face your palm toward the lens.")
            label(789,342,"Auto-capture is on.",DIM)
            label(789,409,setup.message,GREEN if setup.can_capture else AMBER,.55)
            img[433:441,789:1209] = PANEL
            img[433:441,789:789+int(420*setup.progress)] = GREEN
            if setup.can_capture:
                button(789,478,420,"Capture hand   [Space]",32,True)
            else:
                label(789,517,"Press Space when the dot turns green.",DIM,.55)
        button(44,637,210,"Start over   [C]",ord("c"))
        button(274,637,210,"Cancel   [Esc]",27)
        label(787,671,"Only camera settings are saved.",DIM,.54)
        return img
