from unittest import TestCase
import numpy as np
from jarvis_hands.desk_scene import Scene
from jarvis_hands.desk_controls import Action
from jarvis_hands.session import Session
from jarvis_hands import Hand

class SceneTools(TestCase):
    def test_selection_focus_isolate_and_fit(self):
        s=Scene()
        n=len(s.faces()[0])
        s.select(6)
        s.command("focus")
        self.assertGreater(s.scale,1.)
        s.command("isolate")
        self.assertLess(len(s.faces()[0]),n)
        for i in range(len(s.nodes)):
            s.select(i)
            xy=s.faces()[0][:,:,:2]*s.scale*205+s.pan
            self.assertLessEqual(abs(xy).max(),255.001)
        s.command("fit")
        self.assertFalse(s.isolated)
        self.assertEqual(len(s.faces()[0]),n)

    def test_restore_and_history_branch(self):
        s=Scene()
        s.select(6)
        s.apply(Action("move",x=.08))
        edited=s.target.local.copy()
        s.command("restore")
        self.assertEqual(s.spread,0)
        np.testing.assert_array_equal(s.target.local,s.original[6])
        s.undo()
        np.testing.assert_array_equal(s.target.local,edited)
        s.redo()
        self.assertEqual(s.spread,0)
        s.undo()
        s.command("top")
        self.assertFalse(s.future)

    def test_precision_disable(self):
        def stroke(enabled,precision):
            s=Session()
            s.enabled,s.precision=enabled,precision
            for i in range(6):
                a=s.update([Hand(.3+i*.01,.3,.9,side="Right",fingers="-I---")],i/30)
            return a
        self.assertEqual(stroke(False,False).name,"disabled")
        self.assertAlmostEqual(stroke(True,True).x,stroke(True,False).x*.32)
