from unittest import TestCase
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
        self.tick(hand("-I---"), count=5)
        self.tick(hand("-I---",y=.22))
        self.assertGreater(self.s.scale,1.)
        self.tick(hand("--MRP"),count=5)
        self.tick(hand("--MRP",x=.61,y=.26))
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
        self.tick(hand("--MRP"),count=5)
        self.tick(hand("--MRP",x=.6))
        self.tick(self.left,hand("--MRP"),count=5)
        self.tick(self.left,hand("--MRP",x=.6))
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
