"""Validated, local profiles. Only settings and diagnostic events go to disk."""
import json
import logging
import os
import tempfile
from logging.handlers import RotatingFileHandler
from dataclasses import dataclass, field
from pathlib import Path
from .desk_camera import Mirror

GAINS=("pan","zoom","orbit","rotate","move","turn","separate")


def config_dir():
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()/".cache")/"JARVIS"


def camera_index():
    try:
        value=int((config_dir()/"camera.txt").read_text(encoding="ascii"))
        return value if 0<=value<=31 else 0
    except (OSError,ValueError):
        return 0


def logger():
    log=logging.getLogger("jarvis")
    if not log.handlers:
        try:
            config_dir().mkdir(parents=True,exist_ok=True)
            out=RotatingFileHandler(config_dir()/"events.log",maxBytes=256000,backupCount=2,encoding="utf-8")
            out.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            log.addHandler(out)
        except OSError:
            log.addHandler(logging.NullHandler())
        log.setLevel(logging.INFO)
    return log


def atomic(path,text):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,mode="w",encoding="utf-8") as f:
        f.write(text)
    try:
        os.replace(f.name,path)
    finally:
        Path(f.name).unlink(missing_ok=True)


@dataclass
class Profile:
    direction: Mirror = Mirror()
    light: bool = False
    preview: bool = True
    skeleton: bool = True
    pinch: float = .32
    gains: dict = field(default_factory=dict)

    @classmethod
    def load(cls,index):
        root=config_dir()
        p=cls(Mirror.load(root/f"desk-direction-{index}.json") or Mirror())
        try:
            d=json.loads((root/f"profile-{index}.json").read_text(encoding="utf-8"))
            if not isinstance(d,dict) or d.get("version")!=1:
                return p
            for k in ("light","preview","skeleton"):
                if type(d.get(k)) is bool:
                    setattr(p,k,d[k])
            if type(d.get("pinch")) in (float,int) and .15<=d["pinch"]<=.6:
                p.pinch=d["pinch"]
            if isinstance(d.get("gains"),dict):
                p.gains={k:v for k,v in d["gains"].items() if k in GAINS and
                         type(v) in (float,int) and .25<=v<=2}
        except (OSError,ValueError):
            pass
        return p

    def save(self,index):
        root=config_dir()
        self.direction.save(root/f"desk-direction-{index}.json")
        atomic(root/f"profile-{index}.json",json.dumps(dict(version=1,preview=self.preview,
               skeleton=self.skeleton,light=self.light,pinch=self.pinch,gains=self.gains),allow_nan=False))
        atomic(root/"camera.txt",str(index))
