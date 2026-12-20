from unittest import TestCase
from unittest.mock import patch
import cv2
from jarvis_hands import desk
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

    def observe(self,c,hands,count=17):
        for _ in range(count):
            self.t += .04
            c.observe(hands,self.t)

    def test_either_order_with_independent_label_and_direction_corrections(self):
        for first,second in (("Left","Right"),("Right","Left")):
            for swap in (False,True):
                for reflect in (False,True):
                    c=Calibrate(Mirror(reflect))
                    a=hand("TIMRP",second if swap else first)
                    b=hand("TIMRP",first if swap else second)
                    self.observe(c,[a])
                    self.observe(c,[b])  # Assignment uses the frozen sample
                    self.assertTrue(c.assign(first))
                    self.observe(c,[b])
                    self.assertEqual(c.stage,"clear")
                    self.observe(c,[])
                    self.observe(c,[a])
                    self.assertEqual(c.stage,"capture")
                    self.observe(c,[])
                    self.observe(c,[b])
                    self.assertFalse(c.assign(first))
                    self.assertTrue(c.assign(second))
                    self.assertEqual(c.stage,"review")
                    self.assertEqual(c.preview,Mirror(reflect,swap))
                    self.assertEqual(c.preview.hand(a).side,first)
                    self.assertEqual(c.preview.hand(b).side,second)
                    with TemporaryDirectory() as d:
                        path=Path(d)/"direction.json"
                        c.save(path)
                        self.assertEqual(Mirror.load(path),c.preview)

    def test_reflected_twist(self):
        a=Mirror(True).hand(hand("-----",angle=35.))
        b=Mirror(True).hand(hand("-----",angle=52.))
        self.assertAlmostEqual(b.angle-a.angle,-17.)

    def test_calibration_requires_one_stable_hand(self):
        c=Calibrate()
        self.observe(c,[self.left,hand("TIMRP")])
        self.assertFalse(c.assign("Left"))
        for i in range(30):
            self.observe(c,[self.left if i%2 else replace(self.left,side="Right")],1)
        self.assertEqual(c.stage,"capture")
        self.observe(c,[])
        self.observe(c,[self.left],4)
        self.t+=1
        self.observe(c,[self.left],4)
        self.assertEqual(c.stage,"capture")
        self.observe(c,[self.left])
        self.assertTrue(c.assign("Left"))
        with TemporaryDirectory() as d:
            path=Path(d)/"direction.json"
            Mirror(True).save(path)
            with self.assertRaises(ValueError):
                c.save(path)
            self.assertEqual(Mirror.load(path),Mirror(True))

    def test_capture_uses_label_despite_drift_dropouts_and_slow_frames(self):
        for dt in (.033,.23):
            c=Calibrate()
            for i in range(20):
                h=replace(self.left,x=.25+.018*i)
                stamp=i*dt
                c.observe([] if i%5==3 else [h],stamp,received=stamp+.24)
            self.assertEqual(c.stage,"assign")
            self.assertEqual(c.candidate,"Left")

    def test_capture_does_not_reuse_ambiguous_or_stale_frames(self):
        for invalid in ([self.left,hand("TIMRP")],[replace(self.left,side="")]):
            c=Calibrate()
            c.observe([self.left],0)
            c.observe(invalid,.03)
            self.assertFalse(c.freeze(.04))
        c=Calibrate()
        c.observe([self.left],0,received=1.)
        self.assertFalse(c.can_capture)
        c.observe([self.left],2.)
        self.assertFalse(c.freeze(3.))
        c.observe([self.left],4.)
        c.observe([],4.55)
        self.assertFalse(c.freeze(4.56))

    def test_manual_capture_preserves_matching_frame_during_dropout(self):
        c=Calibrate()
        frame=np.full((360,640,3),100,np.uint8)
        blank=np.zeros_like(frame)
        c.observe([self.left],0,frame)
        c.observe([],.05,blank)
        self.assertTrue(c.freeze(.1))
        image=desk.SetupScreen().render(c,blank,[],0)
        np.testing.assert_array_equal(image[200,100],[100,100,100])
        self.assertEqual(c.candidate,"Left")
        self.assertTrue(c.assign("Right"))
        self.assertIsNone(c.snapshot)
        self.observe(c,[])
        self.observe(c,[self.left])
        self.assertFalse(c.freeze(self.t))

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

    def test_setup_in_app_migration_click_keyboard_save_and_cancel(self):
        with TemporaryDirectory() as d:
            path=Path(d)/"JARVIS"/"desk-direction-2.json"
            path.parent.mkdir()
            path.write_text("[false, false]")
            self.assertIsNone(Mirror.load(path))
            self.assertEqual(Mirror.load(path,legacy=True),Mirror())
            both=[self.left,hand("TIMRP")]
            setup=([([self.left],-1)]*16+[([],(1100,440))]+[([],-1)]*10+
                   [([both[1]],-1)]*16+[([],ord("l"))]+[(both,ord("m"))])
            self.run_desk(d,setup+[(both,27),([],ord("q"))])
            self.assertEqual(path.read_text(),"[false, false]")
            self.run_desk(d,setup+[(both,13),([],ord("q"))])
            self.assertEqual(Mirror.load(path),Mirror(True,True))
            self.run_desk(d,[([],ord("c"))]+setup+[(both,27),([],ord("q"))])
            self.assertEqual(Mirror.load(path),Mirror(True,True))

    def test_forced_setup_manual_space_and_click(self):
        with TemporaryDirectory() as d:
            path=Path(d)/"JARVIS"/"desk-direction-2.json"
            Mirror().save(path)
            events=([([self.left],32),([],ord("r"))]+[([],-1)]*10+
                    [([hand("TIMRP")],(900,495)),([],ord("l")),([],13),([],ord("q"))])
            self.run_desk(d,events,"--calibrate")
            self.assertEqual(Mirror.load(path),Mirror(False,True))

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
