"""Own the camera off the UI thread. Reopen a failed device with bounded backoff."""
import time
from queue import Empty,Queue
from threading import Event,Thread
from .desk_camera import Pipeline,latest
from .settings import logger


class CameraFeed:
    def __init__(self,index,width=1280,retry=True):
        self.index,self.width,self.retry=index,width,retry
        self.samples=Queue(1)
        self.stop=Event()
        self.thread=Thread(target=self._run,daemon=True,name="jarvis-camera")
        self.thread.start()

    def _run(self):
        from .vision import camera,detector,detect
        wait=1
        while not self.stop.is_set():
            try:
                with detector() as engine:
                    if self.stop.is_set():
                        return
                    cap=camera(self.index,self.width,mjpg=True)
                    with Pipeline(cap,engine,detect) as pipe:
                        logger().info("Opened camera %s",self.index)
                        last=time.monotonic()
                        while not self.stop.is_set():
                            try:
                                data=pipe.results.get(timeout=.1)
                            except Empty:
                                if time.monotonic()-last > 4:
                                    raise RuntimeError("Camera stalled. Check the USB connection.")
                                continue
                            if isinstance(data,Exception):
                                raise data
                            last=time.monotonic()
                            wait=1
                            latest(self.samples,data)
            except Exception as exc:
                logger().warning("Camera %s: %s",self.index,exc)
                latest(self.samples,RuntimeError(str(exc)[:220]))
                if not self.retry or self.stop.wait(wait):
                    return
                wait=min(8,wait*2)

    def close(self):
        self.stop.set()
        self.thread.join(timeout=1.5)
