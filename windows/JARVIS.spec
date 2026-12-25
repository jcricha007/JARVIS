from pathlib import Path
from PyInstaller.utils.hooks import collect_dynamic_libs, collect_data_files
from jarvis_hands.vision import model_file
from jarvis_hands.display import icon
from PySide6.QtWidgets import QApplication

here=Path(SPECPATH)
app=QApplication.instance() or QApplication([])
ico=str(Path(workpath)/'JARVIS.ico')
assert icon(256).pixmap(256,256).save(ico)
a=Analysis([str(here/'launcher.py')],pathex=[str(here.parent)],
           binaries=collect_dynamic_libs('mediapipe'),
           datas=collect_data_files('mediapipe')+[(str(model_file()),'models')],
           hiddenimports=['mediapipe.tasks.c','jarvis_hands.desktop','jarvis_hands.__main__'],
           excludes=['pytest','IPython','torch','tensorflow','jax','notebook','pandas','scipy'])
pyz=PYZ(a.pure)
gui=EXE(pyz,a.scripts,[],exclude_binaries=True,name="JARVIS",console=False,icon=ico,upx=False)
worker=EXE(pyz,a.scripts,[],exclude_binaries=True,name="JARVIS-Worker",console=True,icon=ico,upx=False)
dist=COLLECT(gui,worker,a.binaries,a.datas,upx=False,name="JARVIS")
