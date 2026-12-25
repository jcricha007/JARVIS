from dataclasses import replace
from unittest import TestCase
from jarvis_hands import Hand
from jarvis_hands.desk_controls import Action
from jarvis_hands.session import Session
from jarvis_hands.worker import legacy
from jarvis_hands.desk_scene import Scene

right = Hand(.6,.3,.95,side="Right",fingers="-I---")
left = replace(right,side="Left",x=.25)


class TestSession(TestCase):
    def test_safety_and_legacy_projection(self):
        session=Session()
        for i in range(30):
            a=session.update([left],i/30)
            self.assertEqual(a.name,"brake")
            self.assertEqual(legacy(a,session.controls.locked).mode,"hold")
        for name in ("chosen","move","turn"):
            self.assertEqual(legacy(Action(name,.1),False).mode,"idle")
        self.assertEqual(legacy(Action("rotate",.1),True).mode,"locked")
        self.assertEqual(legacy(Action("orbit",.1),False).yaw,20)

    def test_recover_identity_and_reject_uncertainty(self):
        s=Session()
        s.update([left,right],0)
        s.update([right,replace(left,side="Right",confidence=.62)],.04)
        self.assertEqual(s.controls.labels,("point","point"))
        self.assertEqual(s.update([replace(right,confidence=.2)],.08),Action("unclear"))
        self.assertEqual(s.update([right],.12,.45),Action("lost"))

    def test_brake_lost_while_moving(self):
        s=Session()
        s.update([left,right],0)
        for i in range(1,15):
            self.assertEqual(s.update([replace(right,x=.6+.012*i)],i/30),Action("brake"))
        for i in range(15,25):
            self.assertFalse(s.update([right],i/30).x)
        self.assertGreater(s.update([replace(right,x=.65)],.85).x,0)

    def test_short_tracking_gap_preserves_undo(self):
        s=Session()
        scene=Scene()
        for i in range(25):
            scene.apply(s.update([] if i==11 else [replace(right,x=.6+.006*i)],i/30))
        self.assertEqual(len(scene.history),1)

    def test_depth_outlier_and_swipe_by_scale(self):
        s=Session()
        for i in range(20):
            a=s.update([replace(h,fingers="-----",palm_size=.14 if i==8 and h==right else .1)
                        for h in (left,right)],i/30)
            self.assertEqual(a,Action("rotate"))
        s=Session()
        steps=[s.update([replace(left,x=.3+.015*i,fingers="-IM--",palm_size=.07)],i/30).step
               for i in range(5)]
        self.assertEqual(sum(steps),1)
