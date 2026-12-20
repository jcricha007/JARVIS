import contextlib
import io
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch
import numpy as np

from jarvis_hands import Motion
from jarvis_hands.__main__ import main
from jarvis_hands.demo import Demo
from jarvis_hands.vision import detect, detector, model_file, hand_side


class Runtime(TestCase):
    def test_demo(self):
        d = Demo()
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        before = d.render(frame, [], "zoom", 30)
        d.move(Motion("roll", roll=15))
        self.assertFalse(np.array_equal(before, d.render(frame, [], "zoom", 30)))
        d.reset()
        self.assertTrue(np.array_equal(before, d.render(frame, [], "zoom", 30)))

    def test_assembly_roundtrip(self):
        d = Demo()
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        def image():
            return d.render(frame, [], "assembly", 30)
        before = image()
        d.move(Motion("assembly", spread=.6))
        self.assertFalse(np.array_equal(before, image()))
        d.move(Motion("assembly", spread=-.6))
        self.assertTrue(np.array_equal(before, image()))

    def test_stream_and_disconnect(self):
        cap, output = Mock(), io.StringIO()
        cap.read.side_effect = [(True, np.zeros((360, 640, 3), dtype=np.uint8)), (False, None)]
        with patch("sys.argv", ["jarvis", "stream"]), patch(
                "jarvis_hands.vision.camera", return_value=cap), patch(
                "jarvis_hands.vision.detector", return_value=contextlib.nullcontext()), patch(
                "jarvis_hands.vision.detect", return_value=([], [])), contextlib.redirect_stdout(
                output), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(), 1)
        cap.release.assert_called_once()
        packet, error = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(set(packet), {"v", "t", "mode", "dx", "dy", "zoom", "roll", "spread", "yaw", "pitch"})
        self.assertEqual(packet["mode"], "idle")
        self.assertEqual(packet["v"], 3)
        self.assertIn("disconnected", error["error"])

    def test_side_falls_back_when_category_name_missing(self):
        self.assertEqual(hand_side([]),"")
        for index,side in ((0,"Right"),(1,"Left"),(-1,"")):
            label=Mock(category_name=None,display_name="",index=index)
            self.assertEqual(hand_side([label]),side)
        self.assertEqual(hand_side([Mock(category_name="",display_name=" right ")]),"Right")
        self.assertEqual(hand_side([Mock(category_name="LEFT",display_name="")]),"Left")

    def test_real_inference_when_installed(self):
        try:
            model_file()
        except RuntimeError:
            self.skipTest("Run jarvis-hands setup for model smoke test")
        with detector() as engine:
            hands, points = detect(engine, np.zeros((360, 640, 3), dtype=np.uint8), 1)
            self.assertEqual((hands, points), ([], []))

    def test_rigid_exploded_rotation(self):
        d = Demo()
        d.move(Motion("assembly", spread=.65))
        before = d.orientation.copy()
        for _ in range(250):
            d.move(Motion("rotate", yaw=2., pitch=-1., roll=3.))
        self.assertEqual(d.exploded, .65)
        self.assertFalse(np.allclose(before, d.orientation))
        np.testing.assert_allclose(d.orientation.T @ d.orientation, np.eye(3), atol=1e-12)
        self.assertAlmostEqual(np.linalg.det(d.orientation), 1.)
        before = d.orientation.copy()
        d.move(Motion("locked"))
        np.testing.assert_array_equal(d.orientation, before)
