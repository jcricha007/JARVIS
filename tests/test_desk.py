from unittest import TestCase
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from queue import Queue
from jarvis_hands.desk_camera import Calibrate, Mirror, latest, Rate
import numpy as np

from jarvis_hands import Hand
from jarvis_hands.desk_controls import Action, DeskControls
from jarvis_hands.desk_scene import Scene


def hand(mask, side="Right", x=.55, y=.3, angle=0.):
    return Hand(x,y,.12 if mask == "--MRP" else .95, angle=angle, side=side,
                fingers=mask, index=(x,y))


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
        self.tick(hand("-I---","Left",.32),count=5)
        self.tick(hand("-I---","Left",.2),count=20)
        self.assertEqual(self.s.target.name,"Bolt 4")
        self.tick()
        self.tick(hand("-I---","Left",.25),count=5)
        self.tick(hand("-I---","Left",.36))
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

    def test_spread_and_reassemble(self):
        a=hand("--MRP","Left",.2)
        self.tick(a,hand("--MRP"),count=5)
        self.tick(a,hand("--MRP",x=.67),count=6)
        self.assertGreater(self.s.spread,.60)
        self.tick(a,hand("--MRP",x=.52),count=6)
        self.assertLess(self.s.spread,.4)
        self.assertEqual(len(self.s.history),1)
        self.s.undo()
        self.assertEqual(self.s.spread,.38)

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
        self.tick(hand("-I---","Left",.28))
        self.tick(hand("-I---","Left",.30))
        self.tick()
        self.tick(hand("-I---","Left",.34))
        self.assertEqual(self.s.selected,1)
        self.tick(hand("-I---","Left",.25),count=2)
        self.assertEqual(self.s.selected,1)

    def test_swipe_pause_rearms(self):
        for x in (.2,.235,.27):
            self.tick(hand("-I---","Left",x))
        self.tick(hand("-I---","Left",.27),count=10)
        for x in (.29,.32,.35):
            self.tick(hand("-I---","Left",x))
        self.assertEqual(self.s.selected,2)

    def test_drift_vertical_and_teleport_do_not_select(self):
        for i in range(40):
            self.tick(hand("-I---","Left",.3+i*.002,.30))
        for i in range(6):
            self.tick(hand("-I---","Left",.38+i*.014,.3+i*.04))
        self.tick(hand("-I---","Left",.12))
        self.assertEqual(self.s.selected,0)

    def test_mirror_calibration_both_axes_of_error(self):
        for sign in (-1,1):
            for side in ("Left","Right"):
                c=Calibrate()
                start=hand("-I---",side,.5)
                for i in range(7):
                    end=hand("-I---",side,.5+.022*i*sign)
                    m=c.observe([end],i*.033)
                self.assertEqual(m,Mirror(sign<0,side=="Left"))
                self.assertEqual(m.hand(end).side,"Right")
                self.assertGreater(m.hand(end).index[0],m.hand(start).index[0])
                self.assertEqual(m.hand(end).y,end.y)
                with TemporaryDirectory() as d:
                    path=Path(d)/"direction.json"
                    m.save(path)
                    self.assertEqual(Mirror.load(path),m)

    def test_reflected_twist(self):
        a=Mirror(True).hand(hand("-----",angle=35.))
        b=Mirror(True).hand(hand("-----",angle=52.))
        self.assertAlmostEqual(b.angle-a.angle,-17.)

    def test_calibration_requires_one_deliberate_hand(self):
        c=Calibrate()
        for i in range(18):
            self.assertIsNone(c.observe([self.left],.033*i))
        self.assertIsNone(c.observe([self.left,self.stop],.7))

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
            self.tick(m.hand(hand("-I---","Right",x)))
        self.assertEqual(self.s.selected,1)
        np.testing.assert_array_equal(self.s.pan,[0.,0.])
