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
from jarvis_hands.vision import detect, detector, model_file


class Runtime(TestCase):
    def test_demo(self):
        d = Demo()
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        before = d.render(frame, [], "ready", 30)
        d.move(Motion("orbit", .04, .03))
        self.assertFalse(np.array_equal(before, d.render(frame, [], "ready", 30)))
        d.reset()
        self.assertTrue(np.array_equal(before, d.render(frame, [], "ready", 30)))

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
        self.assertEqual(set(packet), {"v", "t", "mode", "dx", "dy", "zoom"})
        self.assertEqual(packet["mode"], "release")
        self.assertIn("disconnected", error["error"])

    def test_real_inference_when_installed(self):
        try:
            model_file()
        except RuntimeError:
            self.skipTest("Run jarvis-hands setup for model smoke test")
        with detector() as engine:
            hands, points = detect(engine, np.zeros((360, 640, 3), dtype=np.uint8), 1)
            self.assertEqual((hands, points), ([], []))
