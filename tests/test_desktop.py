import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch, Mock
import time
import numpy as np
from PySide6.QtCore import QTimer,QEvent
from PySide6.QtWidgets import QApplication,QSlider
from jarvis_hands.desktop import Window
from jarvis_hands.desk_camera import Mirror
from jarvis_hands.settings import Profile,camera_index
from jarvis_hands.capture import CameraFeed
from jarvis_hands import Hand


class Desktop(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env=patch.dict(os.environ,LOCALAPPDATA=folder.name)
        env.start()
        self.addCleanup(env.stop)
        self.w=Window(2,False)
        self.w.show()
        self.app.processEvents()
        self.addCleanup(self.dispose)

    def dispose(self):
        self.w.close()
        self.w.deleteLater()
        self.app.sendPostedEvents(None,QEvent.DeferredDelete)
        self.app.processEvents()

    def test_direction_toggles_and_persistence(self):
        w=self.w
        w.reverse.click()
        self.assertEqual(Profile.load(2).direction,Mirror(False,True))
        w.mirror.click()
        self.assertEqual(Profile.load(2).direction,Mirror(True,True))
        self.assertEqual(Profile.load(1).direction,Mirror())
        self.assertEqual(camera_index(),2)

    def test_gui_gestures_and_history(self):
        w=self.w
        w.tree.setCurrentItem(w.items[6])
        w.isolate.click()
        self.assertTrue(w.scene.isolated)
        w.undo.click()
        self.assertFalse(w.scene.isolated)
        w.redo.click()
        w.precision.click()
        self.assertTrue(w.session.precision)
        w.master.click()
        w.consume((np.zeros((360,640,3),np.uint8),[],time.monotonic(),30))
        self.assertEqual(w.last_state,"Controls off")
        w.master.click()
        w.consume((np.zeros((360,640,3),np.uint8),
                   [Hand(.3,.25,.9,side="Left",fingers="-I---")],time.monotonic(),30))
        self.assertEqual(w.last_state,"Braked")
        self.assertFalse(w.grab().isNull())
        w.overlay_button.click()
        self.assertTrue(w.compact)
        self.assertFalse(w.center.isVisible())
        w.overlay_button.click()
        self.assertTrue(w.center.isVisible())

    def test_profile_adjustment(self):
        def adjust():
            dialog=self.app.activeModalWidget()
            dialog.findChildren(QSlider)[1].setValue(123)
            dialog.accept()
        QTimer.singleShot(30,adjust)
        self.w.settings()
        self.assertAlmostEqual(Profile.load(2).gains["pan"],1.23)

    def test_disconnect_and_resume(self):
        w=self.w
        w.feed=SimpleNamespace(samples=Queue(),close=Mock())
        w.feed.samples.put(RuntimeError("unplugged"))
        w.poll()
        self.assertTrue(w.retry.isVisible())
        w.feed.samples.put((np.zeros((360,640,3),np.uint8),[],time.monotonic(),30))
        w.poll()
        self.assertFalse(w.retry.isVisible())

    def test_camera_retry_on_failure(self):
        with patch("jarvis_hands.capture.logger"),patch("jarvis_hands.vision.detector"),patch("jarvis_hands.vision.camera",side_effect=RuntimeError("busy")) as camera:
            feed=CameraFeed(0)
            try:
                for _ in range(2):
                    self.assertIsInstance(feed.samples.get(timeout=3),RuntimeError)
                self.assertEqual(camera.call_count,2)
            finally:
                feed.close()
