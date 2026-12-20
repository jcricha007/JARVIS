from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
import json
import numpy as np
import cv2
from jarvis_hands.desk_controls import Action
from jarvis_hands.qualification import Qualification, TRIALS, replay
from jarvis_hands.vision import model_file


class Checks(TestCase):
    def test_complete_guided_test(self):
        with TemporaryDirectory() as d:
            path=Path(d)/"record.json"
            q=Qualification(2,output=path)
            q.begin()
            for i,(mode,_) in enumerate(TRIALS):
                q.record(i*2,Action(),14,0,30)
                q.record(i*2+.7,Action(),16,0,30)
                action={"next":Action("chosen",step=1),"previous":Action("chosen",step=-1),
                        "zoom_in":Action("zoom",y=.01),"zoom_out":Action("zoom",y=-.01),
                        "explode":Action("separate",x=.01),"compress":Action("separate",x=-.01),
                        "brake":Action("brake")}.get(mode,Action(mode,x=.01))
                q.record(i*2+1,action,20,1,30)
            data=json.loads(path.read_text())
            self.assertTrue(data["complete"])
            self.assertEqual(data["intentional_accuracy"],1.)
            self.assertEqual(data["swipe_accuracy"],1.)
            self.assertNotIn("landmarks",data)
            self.assertEqual(data["max_detected_brake_frame_ms"],20)

    def test_idle_gap_and_partial_report(self):
        q=Qualification(0,"idle")
        for stamp in (0.,.04,1.):
            q.record(stamp,Action("pan",.01),15.,1)
        self.assertFalse(q.report()["complete"])
        self.assertEqual(q.report()["idle_activations"],1)
        self.assertEqual(q.report()["gaps_over_500ms"],1)

    def test_direction_and_interrupted_idle(self):
        from jarvis_hands.qualification import movement
        self.assertEqual(movement(Action("zoom",y=-.2)),"zoom_out")
        self.assertEqual(movement(Action("separate",x=.1)),"explode")
        q=Qualification(0,"idle")
        q.record(.1,Action("disabled"),15.,0)
        q.record(.8,Action("rest"),15.,0,locked=True)
        self.assertIn("controls disabled or view locked",q.report()["warnings"])
        self.assertIn("camera interruption",q.report()["warnings"])

    def test_generated_offline_video(self):
        try:
            model_file()
        except RuntimeError:
            self.skipTest("Install the hand model for replay")
        with TemporaryDirectory() as d:
            path=Path(d)/"blank.avi"
            w=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"MJPG"),30,(320,180))
            self.assertTrue(w.isOpened())
            for i in range(4):
                w.write(np.zeros((180,320,3),dtype=np.uint8))
            w.release()
            result=replay(path)
            self.assertEqual(result["frames"],4)
            self.assertEqual(result["modes"],{"rest":4})
