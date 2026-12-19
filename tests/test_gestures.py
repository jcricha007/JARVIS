import math
import unittest
from types import SimpleNamespace
from jarvis_hands import Controller, Hand, Motion


def tip(x=.3, y=.3, gap=.1):
    return Hand(x, y, gap)


class Gestures(unittest.TestCase):
    def setUp(self):
        self.c = Controller()
        self.t = 0.

    def frame(self, *hands):
        self.t += .033
        return self.c.update(hands, self.t)

    def begin(self, *hands):
        self.assertEqual(self.frame(tip(gap=.8)), Motion("ready"))
        for _ in range(4):
            motion = self.frame(*hands)
        return motion

    def test_requires_open_palm(self):
        for _ in range(10):
            self.assertEqual(self.frame(tip()), Motion())

    def test_orbit_hysteresis_stop(self):
        self.assertEqual(self.begin(tip()), Motion("orbit"))
        self.assertGreater(self.frame(tip(.35, gap=.40)).dx, 0)
        self.assertEqual(self.frame(tip(.36, gap=.6)), Motion("ready"))

    def test_loss_and_reentry(self):
        self.begin(tip())
        self.assertEqual(self.frame(), Motion())
        self.assertEqual(self.frame(tip(.7)), Motion())

    def test_change_mode(self):
        self.begin(tip())
        self.assertEqual(self.frame(tip(), tip(.7)), Motion("hold"))
        self.assertEqual(self.frame(tip()), Motion())

    def test_zoom_order_invariant(self):
        self.assertEqual(self.begin(tip(), tip(.7)), Motion("pan_zoom"))
        m = self.frame(tip(.75), tip(.25))
        self.assertGreater(m.zoom, 1)
        self.assertEqual(m.dx, 0)

    def test_pan(self):
        self.begin(tip(), tip(.7))
        m = self.frame(tip(.35), tip(.75))
        self.assertGreater(m.dx, 0)
        self.assertEqual(m.zoom, 1)

    def test_no_jitter(self):
        self.begin(tip())
        for i in range(30):
            self.assertEqual(self.frame(tip(.3+.001*(-1)**i)), Motion("orbit"))

    def test_invalid_data_jump_and_stall(self):
        for h in [tip(.9), tip(gap=math.nan)]:
            self.begin(tip())
            self.assertEqual(self.frame(h), Motion())
        self.begin(tip())
        self.t += .4
        self.assertEqual(self.frame(tip()), Motion())

    def test_aspect(self):
        p = [SimpleNamespace(x=.5, y=.5) for _ in range(21)]
        p[5] = SimpleNamespace(x=.4, y=.5)
        p[8] = SimpleNamespace(x=.5, y=.55)
        self.assertAlmostEqual(Hand.measure(p, 2).gap, .25)

    def test_clamp(self):
        self.c = Controller(gain=3)
        self.begin(tip())
        self.assertAlmostEqual(self.frame(tip(.42)).dx, .08)
