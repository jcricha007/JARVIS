"""Protocol 4 and foreground host client. Standard library only."""
import json
import math
import os
from pathlib import Path
import queue
import subprocess
import threading
import time
from .desk_controls import Action

PROTOCOL=4
CAPABILITIES={
    "pan":"navigation","orbit":"navigation","zoom":"navigation",
    "separate":"explosion","rotate":"assembly","chosen":"selection","choose":"selection",
    "move":"parts","turn":"parts"}
FEATURES=frozenset(CAPABILITIES.values())
STATES={"rest","brake","locking","locked","disabled","release","lost","gap","palms","unclear"}


def packet(action,stamp,seq,locked,features=FEATURES):
    capability=CAPABILITIES.get(action.name)
    if capability and capability not in features:
        action=Action()
    return dict(v=PROTOCOL,kind="frame",seq=seq,t=stamp,locked=locked,mode=action.name,
                x=action.x,y=action.y,twist=action.twist,step=action.step)


def validate(data,features=FEATURES):
    if not isinstance(data,dict) or data.get("v")!=PROTOCOL:
        raise ValueError("Wrong JARVIS protocol")
    if data.get("kind")=="error":
        raise RuntimeError(str(data.get("error"))[:300])
    if data.get("kind")!="frame" or type(data.get("locked")) is not bool:
        raise ValueError("Invalid JARVIS frame")
    fields=("x","y","twist","t")
    if any(type(data.get(k)) not in (int,float) or not math.isfinite(data[k]) for k in fields):
        raise ValueError("Invalid numeric field")
    x,y,twist,stamp=(data[k] for k in fields)
    mode,step,seq=data.get("mode"),data.get("step"),data.get("seq")
    if (type(mode) is not str or type(step) is not int or abs(step)>1 or
            type(seq) is not int or seq<0 or stamp<0 or max(abs(x),abs(y))>1 or abs(twist)>180):
        raise ValueError("Invalid JARVIS motion")
    feature=CAPABILITIES.get(mode)
    if mode not in STATES and feature not in features:
        raise ValueError("Unsupported JARVIS capability")
    if (step and mode!="chosen" or twist and mode not in ("turn","rotate","orbit") or
            x and mode not in ("move","pan","orbit","rotate","turn","separate") or
            y and mode not in ("move","pan","orbit","rotate","turn","zoom") or
            data["locked"] and feature in ("navigation","explosion") and (x or y or twist)):
        raise ValueError("Mixed or locked motion")
    return Action(mode,x,y,twist,step)


class Client:
    """One child per focused viewport. All host callbacks stay on the UI thread."""
    def __init__(self,features=("navigation",),camera=None,executable=None):
        self.features=frozenset(features)
        if not self.features or not self.features<=FEATURES:
            raise ValueError("Unknown features")
        self.camera=camera
        self.executable=executable
        self.proc=None
        self.viewport=None
        self.locked=False
        self.error=None
        self.seq=-1

    def _launch(self):
        root=Path(os.environ.get("LOCALAPPDATA") or Path.home()/".cache")/"JARVIS"
        exe=self.executable or root/"venv"/("Scripts/python.exe" if os.name=="nt" else "bin/python")
        args=[str(exe)]
        if Path(exe).stem.lower()!="jarvis-worker":
            args+=["-I","-m","jarvis_hands"]
        args+=["stream","--protocol","4","--parent-pipe","--features",",".join(sorted(self.features))]
        if self.camera is not None:
            args+=["--camera",str(self.camera)]
        return subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))

    @staticmethod
    def _read(proc,inbox,errors):
        try:
            with proc.stdout as stream:
                while line:=stream.readline(4096):
                    if len(line)>=4096 or not line.endswith(b"\n"):
                        raise ValueError("Invalid JARVIS line")
                    data=json.loads(line)
                    if not isinstance(data,dict):
                        raise ValueError("Invalid worker output")
                    if "error" in data:
                        raise RuntimeError(str(data["error"])[:300])
                    inbox.put_nowait(data)
            raise RuntimeError("JARVIS disconnected")
        except queue.Full:
            errors.put("Viewport stalled. Restart hand controls.")
        except (ValueError,OSError,RuntimeError) as exc:
            errors.put(str(exc))

    def focus(self,viewport):
        """Pass a stable object for the active viewport, None on hide or blur."""
        if viewport is self.viewport:
            return
        self.close()
        if viewport is None:
            return
        self.inbox=queue.Queue(maxsize=32)
        self.errors=queue.SimpleQueue()
        self.deadline=time.monotonic()+25
        self.proc=self._launch()
        self.viewport=viewport
        self.seq=-1
        self.error=None
        self.locked=False
        threading.Thread(target=self._read,args=(self.proc,self.inbox,self.errors),daemon=True).start()

    def poll(self,viewport,now=None):
        """Drain in order on the UI thread. Stop immediately on error or focus change."""
        if self.proc is None:
            return []
        if viewport is not self.viewport:
            self.close()
            return []
        now=time.monotonic() if now is None else now
        events=[]
        try:
            if not self.errors.empty():
                raise RuntimeError(self.errors.get())
            if now>self.deadline:
                raise RuntimeError("JARVIS stopped responding")
            while True:
                try:
                    data=self.inbox.get_nowait()
                except queue.Empty:
                    break
                action=validate(data,self.features)
                if data["seq"]<=self.seq:
                    raise ValueError("Repeated or unordered packet")
                self.seq=data["seq"]
                self.deadline=now+3
                if not 0<=now-data["t"]<.20:
                    events.clear()
                    continue
                self.locked=data["locked"]
                if action.name in ("brake","lost","disabled","unclear","locking","locked"):
                    events.clear()
                events.append(action)
            return events
        except (ValueError,RuntimeError,OverflowError) as exc:
            self.error=str(exc)
            self.close()
            raise

    def close(self):
        proc=self.proc
        self.proc=self.viewport=None
        if proc is None:
            return
        try:
            proc.stdin.close()
        except OSError:
            pass
        def reap():
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        threading.Thread(target=reap,daemon=True).start()
