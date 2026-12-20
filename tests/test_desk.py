from unittest import TestCase
from types import SimpleNamespace
from unittest.mock import patch
import cv2
from jarvis_hands import desk
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from queue import Queue
from jarvis_hands.desk_camera import Mirror, latest, Rate
import numpy as np

from jarvis_hands import Hand
from jarvis_hands.desk_controls import Action, DeskControls
from jarvis_hands.desk_scene import Scene


def hand(mask, side="Right", x=.55, y=.3, angle=0.):
    return Hand(x,y,.12 if mask == "--MRP" else .95, angle=angle, side=side,
                fingers=mask, index=(x,y))


def palm(side, x, y=.30, width=.018, depth=.054, up=1):
    # Project a wrist, thumb and four upright fingers into the camera plane.
    sign = 1 if side=="Left" else -1
    points = [(x,y+.06*up,0.)] + [(x,y+.03*up,.02)]*4
    for i in range(4):
        offset=i/3-.5
        points.extend((x+sign*width*offset,y-up*dy,-depth*offset)
                      for dy in (.01,.04,.06,.09))
    landmarks=[SimpleNamespace(x=u,y=v,z=z) for u,v,z in points]
    return Hand.measure(landmarks,1.,side=side)


class Trial(TestCase):
    def setUp(self):
        self.s = Scene()
        self.c = DeskControls()
        self.t = 0.
        self.left = hand("TIMRP","Left",.25)
        self.stop = hand("-----","Left",.25)

    def tick(self,*hands,count=1):
        for _ in range(count):
            self.t += .04
            action = self.c.update(hands,self.t)
            self.s.apply(action)
        return action

    def test_one_hand(self):
        self.tick(hand("--MRP"),count=5)
        self.tick(hand("TIMRP"))
        self.assertGreater(self.s.scale,1.)
        self.tick(hand("-I---"), count=5)
        self.tick(replace(hand("-I---"), index=(.61,.26)))
        self.assertGreater(self.s.pan[0],0.)
        self.assertLess(self.s.pan[1],0.)
        self.tick(hand("-----"),count=5)
        a = self.tick(hand("-----",x=.6,y=.35,angle=16.))
        self.assertTrue(a.x and a.y and a.twist)
        self.assertAlmostEqual(np.linalg.det(self.s.camera),1.)

    def test_swipe_once_per_gesture_and_wrap(self):
        self.tick(hand("-IM--","Left",.32),count=5)
        self.tick(hand("-IM--","Left",.2),count=20)
        self.assertEqual(self.s.target.name,"Bolt 4")
        self.tick()
        self.tick(hand("-IM--","Left",.25),count=5)
        self.tick(hand("-IM--","Left",.30))
        self.tick(hand("-IM--","Left",.36))
        self.assertEqual(self.s.selected,0)

    def test_latched_camera_still_allows_edit(self):
        self.tick(self.stop,count=40)
        self.assertTrue(self.c.locked)
        self.tick(count=12)
        self.s.selected=2
        self.tick(hand("-I---"),count=5)
        self.tick(hand("-I---",x=.6))
        self.tick(self.left,hand("-I---"),count=5)
        self.tick(self.left,hand("-I---",x=.6))
        np.testing.assert_array_equal(self.s.pan,[0.,0.])
        self.assertGreater(np.linalg.norm(self.s.target.local[:3,3]),0.)
        self.tick(self.stop,count=16)
        self.assertFalse(self.c.locked)

    def test_drop_left_and_change_mode(self):
        self.tick(self.left,hand("-----"),count=5)
        self.tick(hand("-----"),hand("-----"))  # duplicate handedness
        self.assertEqual(self.tick(hand("-----")).name,"release")
        self.tick(hand("-----",angle=37.),count=7)
        self.assertFalse(self.s.history)
        self.tick()
        self.assertEqual(self.tick(hand("-----",angle=37.)),Action("orbit"))

    def fists(self,x=.50,y=.28,tilt=0.,span=.42,depth=0.,count=1):
        a=hand("-----","Left",x-span/2,y-tilt)
        b=hand("-----","Right",x+span/2,y+tilt)
        return self.tick(replace(a,palm_size=.1*(1-depth)),
                         replace(b,palm_size=.1*(1+depth)),count=count)

    def test_grip_axes_and_common_depth(self):
        self.fists(count=6)
        yaw=self.fists(x=.55)
        self.assertGreater(yaw.x,0.)
        self.assertEqual((yaw.y,yaw.twist),(0.,0.))
        self.fists(x=.55,count=10)
        pitch=self.fists(x=.55,y=.22)
        self.assertLess(pitch.y,0.)
        self.assertEqual((pitch.x,pitch.twist),(0.,0.))
        self.fists(x=.55,y=.22,count=10)
        roll=self.fists(x=.55,y=.22,tilt=.055)
        self.assertGreater(roll.twist,0.)
        self.assertEqual((roll.x,roll.y),(0.,0.))
        self.tick(count=8)
        self.fists(y=.3,count=6)
        for size in (.09,.1,.11,.12):
            self.assertEqual(self.tick(replace(self.stop,palm_size=size),
                                       replace(hand("-----",x=.75),palm_size=size)),Action("rotate"))
        self.assertGreater(self.fists(y=.3,depth=.18,count=3).x,0.)

    def test_grip_preserves_rigid_assembly_and_camera_at_any_spacing(self):
        for spread in (0.,.4,1.):
            self.setUp()
            s=self.s
            s.spread=spread
            s.selected=6
            self.c.locked=True
            s.nodes[0].local[:3,3]=[.2,.15,.1]
            s.nodes[6].local[1,3]+=.05
            camera=s.camera.copy()
            before=[n.world(spread) for n in s.nodes]
            self.fists(count=20)
            self.fists(x=.56,y=.32,tilt=.04,count=18)
            delta=s.nodes[0].local @ np.linalg.inv(before[0])
            self.assertFalse(np.allclose(delta,np.eye(4)))
            np.testing.assert_allclose(delta@np.r_[s.pivot,1.],np.r_[s.pivot,1.],atol=1e-10)
            for node,old in zip(s.nodes,before):
                np.testing.assert_allclose(node.world(spread),delta@old,atol=1e-10)
            self.assertTrue(self.c.locked)
            self.assertEqual((s.scale,s.selected,s.spread),(1.,6,spread))
            np.testing.assert_array_equal(s.pan,[0.,0.])
            np.testing.assert_array_equal(s.camera,camera)
            self.assertEqual(len(s.history),1)
            s.undo()
            for node,old in zip(s.nodes,before):
                np.testing.assert_array_equal(node.world(spread),old)

    def test_grip_does_not_leak_to_single_fist_or_part_edit(self):
        self.fists(count=7)
        self.fists(x=.55,count=6)
        fixed=self.s.nodes[0].local.copy()
        camera=self.s.camera.copy()
        self.tick(self.stop,count=22)
        self.assertFalse(self.c.locked)
        self.tick(hand("-----"),count=9)
        self.tick(hand("-----",x=.63),count=8)
        self.tick(self.left,hand("-----"),count=7)
        self.tick(self.left,hand("-----",angle=26.),count=7)
        np.testing.assert_array_equal(self.s.nodes[0].local,fixed)
        np.testing.assert_array_equal(self.s.camera,camera)
        self.tick(count=8)
        self.tick(self.stop,count=16)
        self.assertTrue(self.c.locked)

    def test_grip_gap_brake_and_reentry(self):
        self.fists(count=7)
        self.fists(tilt=.04,count=5)
        fixed=self.s.nodes[0].local.copy()
        self.tick(self.stop,count=2)
        self.fists(x=.41,count=6)
        np.testing.assert_array_equal(self.s.nodes[0].local,fixed)
        self.fists(x=.46,count=5)
        self.assertEqual(len(self.s.history),1)
        before=self.s.nodes[0].local.copy()
        self.assertEqual(self.tick(hand("-I---","Left"),hand("-----")),Action("brake"))
        self.fists(x=.56,count=9)
        np.testing.assert_array_equal(self.s.nodes[0].local,before)
        self.fists(x=.51,count=5)
        self.assertEqual(len(self.s.history),2)

    def test_grip_span_overlap_and_mirroring(self):
        self.fists(count=5)
        for span in (.48,.38,.25,.08,.34):
            self.fists(span=span,count=5)
        self.assertFalse(self.s.history)
        self.assertEqual(self.s.spread,.38)
        for reflect in (True,False):
            c=DeskControls()
            mirror=Mirror(reflect,True)
            for i in range(9):
                hands=[hand("-----","Left",.25),hand("-----","Right",.75)]
                if i==8:
                    hands=[replace(h,x=h.x+.04,y=h.y+.04*j) for j,h in enumerate(hands)]
                action=c.update([mirror.hand(h) for h in reversed(hands)],i*.04)
            self.assertEqual(action.x<0,reflect)
            self.assertEqual(action.twist<0,reflect)

    def test_symmetric_grip_with_duplicate_labels_then_prayer(self):
        self.tick(hand("-----","Left",.25),hand("-----","Left",.75),count=8)
        self.tick(hand("-----","Left",.31),hand("-----","Left",.81),count=8)
        self.assertFalse(self.c.locked)
        self.assertFalse(np.allclose(self.s.nodes[0].local,np.eye(4)))
        fixed=self.s.nodes[0].local.copy()
        self.assertEqual(self.tick(palm("Left",.45),palm("Right",.55)),Action("separate"))
        self.tick(palm("Left",.34),palm("Right",.66),count=6)
        self.assertGreater(self.s.spread,.8)
        np.testing.assert_array_equal(self.s.nodes[0].local,fixed)
        self.assertEqual(len(self.s.history),2)

    def test_grip_compound_rotation_returns_to_start(self):
        for _ in range(100):
            for x,y,twist in ((.02,0,2.),(0,.04,0.),(-.02,0,0.),(0,-.04,-2.)):
                self.s.apply(Action("rotate",x,y,twist))
        np.testing.assert_allclose(self.s.nodes[0].local,np.eye(4),atol=1e-12)
        self.assertEqual(len(self.s.history),1)

    def test_prayer_landmarks(self):
        for side in ("Left","Right"):
            self.assertTrue(palm(side,.45).prayer)
            self.assertTrue(palm(side,.45,depth=0.).prayer)
            self.assertFalse(palm(side,.45,depth=-.055).prayer)
            self.assertFalse(palm(side,.45,up=-1).prayer)
            self.assertFalse(palm(side,.45,width=.065,depth=0.).prayer)

    def test_spread_and_reassemble(self):
        self.tick(palm("Left",.46),palm("Right",.54),count=5)
        self.tick(palm("Left",.40),palm("Right",.60),count=6)
        self.assertGreater(self.s.spread,.60)
        self.tick(palm("Left",.47),palm("Right",.53),count=6)
        self.assertLess(self.s.spread,.4)
        self.assertEqual(len(self.s.history),1)
        self.s.undo()
        self.assertEqual(self.s.spread,.38)

    def test_quick_prayer_pull_and_reentry_to_compress(self):
        self.tick(palm("Left",.46),palm("Right",.54))
        self.tick(palm("Left",.32),palm("Right",.68),count=8)
        self.assertGreater(self.s.spread,.95)
        self.tick(count=10)
        self.tick(palm("Left",.30),palm("Right",.70))
        self.tick(palm("Left",.45),palm("Right",.55),count=8)
        self.assertLess(self.s.spread,.30)
        self.assertEqual(len(self.s.history),2)

    def test_prayer_reacquires_after_occlusion(self):
        self.tick(palm("Right",.5),count=5)
        self.tick(palm("Left",.47),palm("Right",.53))
        self.tick(palm("Left",.41),palm("Right",.59),count=6)
        before=self.s.spread
        self.tick(palm("Right",.5),count=3)
        self.tick(palm("Left",.37),palm("Right",.63),count=5)
        self.assertEqual(before,self.s.spread)
        self.tick(palm("Left",.34),palm("Right",.66),count=5)
        self.assertGreater(self.s.spread,before)
        self.assertEqual(self.s.scale,1.)
        self.assertEqual(len(self.s.history),1)

    def test_prayer_uses_horizontal_separation_only(self):
        self.tick(palm("Left",.4),palm("Right",.6),count=5)
        self.tick(palm("Left",.46,.24),palm("Right",.66,.36),count=5)
        self.assertFalse(self.s.history)
        self.c.locked=True
        self.tick(palm("Left",.35),palm("Right",.72),count=6)
        self.assertFalse(self.s.history)

    def test_no_assembly_change_from_pinches_or_flat_palms(self):
        for mask in ("--MRP","TIMRP"):
            self.tick(hand(mask,"Left",.45),hand(mask,x=.55),count=6)
            self.tick(hand(mask,"Left",.39),hand(mask,x=.61),count=6)
        self.assertFalse(self.s.history)

    def test_mirrored_prayer_with_ambiguous_side_labels(self):
        mirror=Mirror(True,True)
        for gap in (.04,.07,.11,.14,.17):
            self.tick(mirror.hand(palm("Left",.5-gap)),
                      mirror.hand(palm("Left",.5+gap)))
        self.assertGreater(self.s.spread,.70)
        self.assertEqual(self.s.selected,0)

    def test_nested_rigid_transform_and_undo(self):
        s=self.s
        s.selected=2
        plate,bolt=s.nodes[3],s.nodes[6]
        def relative():
            return np.linalg.inv(plate.world(s.spread)) @ bolt.world(s.spread)
        before=relative()
        fixed=s.nodes[1].world(s.spread)
        for _ in range(10):
            s.apply(Action("turn",.02,-.02,3.))
        np.testing.assert_allclose(relative(),before,atol=1e-10)
        np.testing.assert_array_equal(fixed,s.nodes[1].world(s.spread))
        s.selected=6
        sibling=s.nodes[7].world(s.spread)
        s.apply(Action("move",.04,.05))
        np.testing.assert_array_equal(sibling,s.nodes[7].world(s.spread))
        self.assertFalse(np.allclose(relative(),before))
        s.undo()
        np.testing.assert_allclose(relative(),before,atol=1e-10)
        s.undo()
        np.testing.assert_array_equal(s.nodes[2].local,np.eye(4))

    def test_rest_and_invalid_tracking(self):
        self.tick(hand("TIMRP"),count=8)
        self.tick(hand("TIMRP",x=.64))
        self.tick(hand("-----",angle=float("nan")))
        self.assertFalse(self.s.history)

    def test_selected_part_is_visually_distinct(self):
        _,neutral=self.s.faces()
        self.s.selected=6
        _,highlight=self.s.faces()
        changed=np.any(neutral!=highlight,axis=1)
        self.assertEqual(changed.sum(),len(self.s.target.vertices))

    def test_pinch_uses_gap_and_can_reverse(self):
        self.tick(hand("TI---"),count=4)
        self.tick(hand("--MRP"),count=6)
        minimum=self.s.scale
        self.assertLess(minimum,1.)
        self.tick(hand("TIMRP"),count=7)
        self.assertGreater(self.s.scale,minimum)
        np.testing.assert_array_equal(self.s.pan,[0.,0.])

    def test_short_swipe_with_missing_detection(self):
        self.tick(hand("-IM--","Left",.28))
        self.tick(hand("-IM--","Left",.30))
        self.tick()
        self.tick(hand("-IM--","Left",.34))
        self.assertEqual(self.s.selected,1)
        self.tick(hand("-IM--","Left",.25),count=2)
        self.assertEqual(self.s.selected,1)

    def test_swipe_pause_rearms(self):
        for x in (.2,.235,.27):
            self.tick(hand("-IM--","Left",x))
        self.tick(hand("-IM--","Left",.27),count=10)
        for x in (.29,.32,.35):
            self.tick(hand("-IM--","Left",x))
        self.assertEqual(self.s.selected,2)

    def test_drift_vertical_and_teleport_do_not_select(self):
        for i in range(40):
            self.tick(hand("-IM--","Left",.3+i*.002,.30))
        for i in range(6):
            self.tick(hand("-IM--","Left",.38+i*.014,.3+i*.04))
        self.tick(hand("-IM--","Left",.12))
        self.assertEqual(self.s.selected,0)

    def test_brake_holds_and_reanchors_pan_for_undo(self):
        self.tick(hand("-I---"),count=5)
        self.tick(hand("-I---",x=.63))
        start=self.s.pan.copy()
        for x in (.1,.2,.3,.4,.5):
            a=self.tick(hand("-I---","Left",x),hand("-I---",x=.75-x))
            self.assertEqual(a,Action("brake"))
        self.assertEqual(self.tick(hand("-I---",x=.6),count=2),Action("brake"))
        self.tick(hand("-I---","Left"),hand("-I---",x=.3))
        self.tick(hand("-I---",x=.3),count=10)
        np.testing.assert_array_equal(self.s.pan,start)
        self.assertEqual(self.s.selected,0)
        self.assertFalse(self.c.locked)
        self.tick(hand("-I---",x=.39))
        self.assertGreater(self.s.pan[0],start[0])
        self.s.undo()
        np.testing.assert_array_equal(self.s.pan,start)

    def test_brake_interrupts_edit_and_switches_to_zoom(self):
        self.tick(self.left,hand("-----"),count=5)
        self.tick(self.left,hand("-----",angle=21))
        local=self.s.target.local.copy()
        pointer=replace(hand("TI---","Left"),gap=.2)
        for mask in ("-----","--MRP","TIMRP","-I---"):
            self.assertEqual(self.tick(pointer,hand(mask),count=5),Action("brake"))
        self.tick(hand("--MRP"),count=8)
        self.assertEqual(self.s.scale,1.)
        self.tick(hand("TIMRP"))
        self.assertGreater(self.s.scale,1.)
        np.testing.assert_array_equal(self.s.target.local,local)

    def test_brake_cancels_swipe_and_preserves_camera_lock(self):
        self.c.locked=True
        for x in (.2,.23):
            self.tick(hand("-IM--","Left",x))
        self.tick(hand("-I---","Left",.26),count=14)
        self.tick(hand("-IM--","Left",.29),count=5)
        self.assertEqual(self.s.selected,0)
        self.assertTrue(self.c.locked)
        for x in (.315,.34,.365):
            self.tick(hand("-IM--","Left",x))
        self.assertEqual(self.s.selected,1)
        self.assertTrue(self.c.locked)

    def test_swipe_tracks_mean_of_both_tips_and_rejects_a_spike(self):
        for x in (.2,.2,.2,.33,.2,.2):
            self.tick(replace(hand("-IM--","Left"),index=(x,.3),middle=(x+.02,.3)))
        self.assertEqual(self.s.selected,0)
        for x in (.20,.23,.26,.30,.34,.30,.26,.21):
            self.tick(replace(hand("TIM--","Left"),index=(.2,.3),middle=(x,.3)))
        self.assertEqual(self.s.selected,1)

    def test_swipe_after_lift_and_during_right_hand_motion(self):
        for x,y in ((.3,.48),(.3,.41),(.3,.35),(.3,.27),(.28,.27),(.245,.28)):
            self.tick(hand("-IM--","Left",x,y),hand("-I---",x=1-x))
        self.assertEqual(self.s.target.name,"Bolt 4")
        self.assertFalse(self.s.history)

    def test_one_select_per_stroke_at_multiple_tracking_rates(self):
        for hz in (10,15,24,30,60):
            for direction in (-1,1):
                c=DeskControls()
                steps=[]
                for i in range(hz):
                    t=i/hz
                    shift=.085*max(0,1-abs(t-.30)/.30)
                    h=hand("-IM--","Left",.4+direction*shift)
                    a=c.update([h],t)
                    if a.step:
                        steps.append(a.step)
                self.assertEqual(steps,[direction],(hz,direction))

    def test_brake_ends_separation_without_triggering_pan_or_zoom(self):
        self.tick(palm("Left",.46),palm("Right",.54),count=6)
        self.tick(palm("Left",.40),palm("Right",.60))
        before=self.s.spread
        self.assertGreater(before,.38)
        self.tick(hand("-I---","Left"),palm("Right",.66),count=6)
        self.tick(palm("Left",.36),palm("Right",.64),count=10)
        self.assertEqual(before,self.s.spread)
        self.assertEqual(self.s.scale,1.)
        self.assertEqual(self.s.selected,0)
        np.testing.assert_array_equal(self.s.pan,[0.,0.])

    def test_direction_profiles_and_legacy_format(self):
        with TemporaryDirectory() as d:
            path=Path(d)/"settings.json"
            self.assertIsNone(Mirror.load(path))
            path.write_text("[false, true]")
            self.assertEqual(Mirror.load(path),Mirror(False,True))
            for reflect in (False,True):
                for swap in (False,True):
                    m=Mirror(reflect,swap)
                    m.save(path)
                    self.assertEqual(Mirror.load(path),m)
                    h=m.hand(replace(hand("-IM--","Left",.2),middle=(.25,.3)))
                    self.assertEqual(h.side,"Right" if swap else "Left")
                    self.assertEqual(h.middle,(.75 if reflect else .25,.3))
            path.write_text('{"version":2,"swap":true,"reflect":"false"}')
            self.assertIsNone(Mirror.load(path))

    def test_reflected_twist(self):
        a=Mirror(True).hand(hand("-----",angle=35.))
        b=Mirror(True).hand(hand("-----",angle=52.))
        self.assertAlmostEqual(b.angle-a.angle,-17.)

    def run_desk(self,folder,events,*args):
        frame=np.zeros((360,640,3),np.uint8)
        events=iter(events)
        def sample(timeout):
            hands,key=next(events)
            self.t+=.04
            clock.monotonic.return_value=self.t
            def respond(delay):
                if isinstance(key,tuple):
                    register.call_args.args[1](cv2.EVENT_LBUTTONDOWN,*key,0,None)
                    return -1
                return key
            wait.side_effect=respond
            return frame,hands,self.t,30
        with (patch.dict("os.environ",LOCALAPPDATA=folder),
              patch("sys.argv",["desk","--camera","2",*args]),
              patch("jarvis_hands.vision.camera"),patch("jarvis_hands.vision.detector"),
              patch.object(desk,"Pipeline") as pipeline,patch.object(desk,"time") as clock,
              patch("cv2.namedWindow"),patch("cv2.setMouseCallback") as register,
              patch("cv2.imshow"),patch("cv2.getWindowProperty",return_value=1),
              patch("cv2.waitKey") as wait,patch("cv2.destroyAllWindows")):
            pipeline.return_value.__enter__.return_value.results.get.side_effect=sample
            desk.main()

    def test_no_setup_and_independent_click_and_key_reversal(self):
        with TemporaryDirectory() as d:
            path=Path(d)/"JARVIS"/"desk-direction-2.json"
            self.run_desk(d,[([],ord("c")),([],ord("q"))])
            self.assertEqual(Mirror.load(path),Mirror(False,True))
            self.run_desk(d,[([],(1100,690)),([],ord("q"))],"--calibrate")
            self.assertEqual(Mirror.load(path),Mirror(True,True))
            self.run_desk(d,[([],(810,690)),([],ord("q"))])
            self.assertEqual(Mirror.load(path),Mirror(True,False))
            self.run_desk(d,[([],ord("m")),([],ord("q"))])
            self.assertEqual(Mirror.load(path),Mirror())

    def test_latest_and_fps(self):
        q=Queue(1)
        latest(q,1)
        latest(q,2)
        self.assertEqual(q.get_nowait(),2)
        r=Rate()
        for i in range(40):
            fps=r.tick(i/30)
        self.assertAlmostEqual(fps,30.)

    def test_zoom_out_from_open_palm(self):
        self.tick(hand("TIMRP"),count=6)
        self.tick(hand("--MRP"),count=5)
        self.assertLess(self.s.scale,.8)

    def test_mirrored_left_swipe_selects_next(self):
        m = Mirror(True,True)
        for x in (.7,.67,.64,.61):
            self.tick(m.hand(hand("-IM--","Right",x)))
        self.assertEqual(self.s.selected,1)
        np.testing.assert_array_equal(self.s.pan,[0.,0.])
