import math
import unittest
from types import SimpleNamespace
from jarvis_hands import Controller, Hand, Motion


def tip(x=.3, y=.3, gap=.1, **kw):
    return Hand(x, y, gap, **kw)


class Gestures(unittest.TestCase):
    def setUp(self):
        self.c = Controller()
        self.t = 0.

    def frame(self, *hands):
        self.t += .033
        return self.c.update(hands, self.t)

    def test_pinch_start(self):
        self.assertEqual(self.frame(tip()), Motion("zoom"))
        m = self.frame(tip(gap=.7))
        self.assertGreater(m.zoom, 1.)
        self.assertEqual(m.dx, 0.)

    def test_open_start(self):
        self.assertEqual(self.frame(tip(gap=.9)), Motion("zoom"))
        self.assertLess(self.frame(tip(gap=.1)).zoom, 1.)

    def test_pan(self):
        self.assertEqual(self.frame(tip(three=True)), Motion("pan"))
        m = self.frame(tip(.37, .27, gap=.8, three=True))
        self.assertGreater(m.dx, 0.)
        self.assertLess(m.dy, 0.)
        self.assertEqual(m.zoom, 1.)

    def test_z_roll_wrap(self):
        self.assertEqual(self.frame(tip(three=True, depth=.8, angle=178)), Motion("roll"))
        m = self.frame(tip(.4, three=True, depth=.58, angle=-165))
        self.assertGreater(m.roll, 0.)
        self.assertLess(m.roll, 18.)
        self.assertEqual(m.dx, 0.)
        self.assertEqual(self.frame(tip(three=True, depth=.2)), Motion("pan"))

    def test_two_hands_override_and_reverse(self):
        self.frame(tip(three=True))
        self.assertEqual(self.frame(tip(.4), tip(.6)), Motion("assembly"))
        a = self.frame(tip(.68, gap=.8), tip(.32, three=True))
        self.assertGreater(a.spread, 0.)
        self.assertEqual(a.zoom, 1.)
        self.assertEqual(a.dx, 0.)
        self.assertLess(self.frame(tip(.4), tip(.6)).spread, 0.)
        self.assertEqual(self.frame(tip(.55, gap=1)), Motion())
        self.t += .29
        self.assertEqual(self.frame(tip(.55, gap=.1)), Motion("zoom"))

    def test_two_hands_together_translate_without_motion(self):
        self.frame(tip(), tip(.6))
        self.assertEqual(self.frame(tip(.4), tip(.7)), Motion("assembly"))

    def test_loss_stall_hand_change_and_reentry(self):
        self.frame(tip(side="Left"))
        self.assertEqual(self.frame(tip(gap=.8, side="Right")), Motion("zoom"))
        self.assertEqual(self.frame(), Motion())
        self.assertEqual(self.frame(tip(.7)), Motion("zoom"))
        self.t += .5
        self.assertEqual(self.frame(tip(.7, gap=.9)), Motion("zoom"))
        self.assertEqual(self.frame(tip(gap=math.nan)), Motion())

    def test_no_jitter(self):
        for i in range(30):
            self.assertEqual(self.frame(tip(.3, gap=.5+.01*(-1)**i)), Motion("zoom"))

    def test_pan_does_not_reuse_zoom_anchor(self):
        self.frame(tip())
        self.assertEqual(self.frame(tip(.4, three=True)), Motion("pan"))
        self.assertEqual(self.frame(tip(.33, gap=.9)), Motion("zoom"))

    def test_three_finger_landmarks(self):
        # Straight thumb, index, middle. Ring and little bent toward palm.
        points = [(.5,.6,0), (.46,.55,0), (.42,.51,0), (.38,.49,0), (.34,.47,0)]
        for i, x in enumerate((.44, .48, .52, .56)):
            points += [(x,.46,0), (x,.40,0), (x,.37,0), (x,.33 if i < 2 else .49,0)]
        lm = [SimpleNamespace(x=x,y=y,z=z) for x,y,z in points]
        hand = Hand.measure(lm, 1.)
        self.assertTrue(hand.three)
        self.assertAlmostEqual(hand.depth, 0.)
        for i in (5,9):
            for j in range(1,4):
                lm[i+j].y = .46
                lm[i+j].z = -.04*j
        self.assertGreater(Hand.measure(lm, 1.).depth, .8)
        self.assertTrue(Hand.measure(lm, 1.).three)
        lm[16].y = .33
        self.assertFalse(Hand.measure(lm, 1.).three)

    def test_aspect(self):
        p = [SimpleNamespace(x=.5, y=.5) for _ in range(21)]
        p[5] = SimpleNamespace(x=.4, y=.5)
        p[8] = SimpleNamespace(x=.5, y=.55)
        self.assertAlmostEqual(Hand.measure(p, 2).gap, .25)

    def test_clamp(self):
        self.c = Controller(gain=3)
        self.frame(tip(three=True))
        self.assertAlmostEqual(self.frame(tip(.42, three=True)).dx, .10)
