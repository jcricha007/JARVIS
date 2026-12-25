from unittest import TestCase
from unittest.mock import Mock, patch
from types import SimpleNamespace
import io,json,queue
from contextlib import redirect_stdout,redirect_stderr
from jarvis_hands.host import Action,Client,packet,validate
from jarvis_hands.__main__ import main

class Host(TestCase):
    def test_actions_roundtrip_and_filter(self):
        for a in (Action("move",.03),Action("turn",twist=12),Action("rotate",.1,.1,8),
                  Action("chosen",step=1),Action("separate",.07),Action("brake")):
            self.assertEqual(validate(packet(a,1.,0,False)),a)
        self.assertEqual(validate(packet(Action("move",.1),1.,0,False,{"navigation"})),Action())

    def test_reject_invalid(self):
        for changes in (dict(mode="edit"),dict(mode="rest",x=.1),dict(v=3),dict(step=True),
                        dict(x=float("nan")),dict(twist=200),dict(locked=True,x=.02)):
            d=packet(Action("pan"),1.,0,False)
            d.update(changes)
            with self.assertRaises(ValueError):
                validate(d)

    def test_focus_and_order(self):
        c=Client(["navigation","selection"])
        c.proc=Mock()
        c.viewport=object()
        c.deadline=10.
        c.errors=queue.SimpleQueue()
        c.inbox=queue.Queue()
        for i,a in enumerate([Action("pan",.1),Action("chosen",step=1),Action()]):
            c.inbox.put(packet(a,i*.16, i,False))
        self.assertEqual(c.poll(c.viewport,.33),[Action("chosen",step=1),Action()])
        c.inbox.put(packet(Action("pan",.1),.34,3,False))
        c.inbox.put(packet(Action("brake"),.35,4,False))
        self.assertEqual(c.poll(c.viewport,.36),[Action("brake")])
        self.assertEqual(c.poll(None),[])
        self.assertIsNone(c.proc)

    def test_worker_v4(self):
        fake=SimpleNamespace(samples=queue.Queue(),close=Mock())
        fake.samples.put((None,[],1.,30))
        fake.samples.put(RuntimeError("detached"))
        output=io.StringIO()
        with patch("sys.argv",["jarvis","stream","--protocol","4"]),patch(
            "jarvis_hands.capture.CameraFeed",return_value=fake),patch(
            "jarvis_hands.__main__.time.monotonic",return_value=1.02),redirect_stdout(output),redirect_stderr(io.StringIO()):
            self.assertEqual(main(),1)
        frame,failure=map(json.loads,output.getvalue().splitlines())
        self.assertEqual(validate(frame),Action())
        self.assertEqual(failure,dict(v=4,kind="error",error="detached"))
        fake.close.assert_called_once()
