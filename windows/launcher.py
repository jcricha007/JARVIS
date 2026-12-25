"""Both launchers share the same frozen runtime, DLLs and verified model."""
import sys
from pathlib import Path
from multiprocessing import freeze_support

if __name__ == "__main__":
    freeze_support()
    if Path(sys.executable).stem.lower()=="jarvis-worker":
        from jarvis_hands.__main__ import main
    else:
        from jarvis_hands.desktop import main
    raise SystemExit(main())
