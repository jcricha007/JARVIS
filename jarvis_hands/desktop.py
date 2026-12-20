"""Native JARVIS desktop. The Qt thread owns the scene and all widgets."""
import sys
import time
import argparse
from queue import Empty
from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QKeySequence, QShortcut, QPixmap, QColor, QPainter, QFont
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QLabel,QPushButton,
    QHBoxLayout,QVBoxLayout,QTreeWidget,QTreeWidgetItem,QFrame,QSizePolicy,
    QSplashScreen,QMenu,QScrollArea,QDialog,QFormLayout,QSlider,QSpinBox,QCheckBox)
from .display import Viewport, icon, preview
from .desk_scene import Scene
from .desk_camera import Mirror, Rate
from .session import Session
from .settings import Profile, config_dir, camera_index, logger
from .capture import CameraFeed
from .qualification import Qualification

APP_VERSION="0.1.0-rc1"
GESTURES={
    "pan":("Pan","Right index"),"orbit":("Orbit","Right fist"),
    "zoom":("Zoom","Right pinch"),"separate":("Explode","Prayer hands"),
    "rotate":("Rotate assembly","Two fists"),"choose":("Select","Two-finger swipe"),
    "move":("Move part","Palm + index"),"turn":("Turn part","Palm + fist"),
    "brake":("Brake","Left index"),"locking":("Lock view","Left fist")}
STATES={k:v[0] for k,v in GESTURES.items()}
STATES.update(rest="Ready",locked="Camera locked",release="Relax hands",lost="Tracking lost",
              gap="Reacquiring",palms="Align upright palms",chosen="Part selected",
              unclear="Check hand position",disabled="Controls off",brake="Braked")


def row(layout,spacing=8):
    r=QHBoxLayout()
    r.setSpacing(spacing)
    layout.addLayout(r)
    return r


def label(text,kind=""):
    w=QLabel(text)
    w.setObjectName(kind)
    return w


def button(layout,title,fn,kind="",check=False):
    b=QPushButton(title)
    b.setObjectName(kind)
    b.setCheckable(check)
    b.clicked.connect(lambda _=False:fn())
    b.setCursor(Qt.PointingHandCursor)
    layout.addWidget(b)
    return b


def stylesheet(light):
    bg,panel,border,fg,dim,accent,soft=(
        ("#e8eef1","#ffffff","#d4dfe4","#132734","#506574","#087465","#d9f4ec")
        if light else ("#0d1219","#151e28","#273442","#edf3f7","#9aafbe","#76ebc4","#1d3937"))
    return f"""
    QWidget {{font: 13px "Segoe UI";color:{fg};background:transparent;}}
    QMainWindow,QDialog,QMenu,QWidget#root {{background:{bg};}}
    QFrame#panel,QMenu {{background:{panel};border:1px solid {border};border-radius:9px;}}
    QLabel#title {{font-size:19px;font-weight:700;letter-spacing:3px;}}
    QLabel#section {{font-weight:600;font-size:11px;letter-spacing:1.4px;color:{dim};}}
    QLabel#dim {{color:{dim};font-size:12px;}}
    QLabel#status {{font-size:20px;font-weight:600;color:{accent};}}
    QLabel#alert {{color:{"#945312" if light else "#ffc576"};font-weight:600;}}
    QPushButton,QSpinBox {{padding:7px 10px;border:1px solid {border};border-radius:6px;background:{panel};}}
    QPushButton:hover,QMenu::item:selected {{background:{soft};border-color:{accent};}}
    QPushButton:checked,QPushButton#active {{color:{accent};background:{soft};border:1px solid {accent};}}
    QPushButton:disabled {{color:{dim};border:0;}}
    QTreeWidget,QScrollArea {{border:0;outline:0;}}
    QTreeWidget::item {{height:32px;padding:0 4px;}}
    QTreeWidget::item:selected {{background:{soft};color:{accent};border-radius:4px;}}
    QMenu::item {{padding:9px 24px;}}
    QToolTip {{background:{panel};color:{fg};padding:4px;}}
    QSlider::groove:horizontal {{height:5px;background:{border};}}
    QSlider::handle:horizontal {{background:{accent};width:14px;margin:-5px 0;border-radius:6px;}}
    QCheckBox::indicator {{border:1px solid {dim};width:15px;height:15px;border-radius:3px;}}
    QCheckBox::indicator:checked {{background:{accent};}}
    """


class Window(QMainWindow):
    def __init__(self,index,connect=True):
        super().__init__()
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("JARVIS  •  Assembly workspace")
        self.setWindowIcon(icon())
        self.resize(1320,810)
        self.scene=Scene()
        self.camera=index
        self.session=Session()
        self.profile=Profile.load(index)
        self.feed=None
        self.connected=connect
        self.compact=False
        self.last_state="Ready"
        self.rate=Rate()
        self.stats=None
        self.last_frame=0.
        body=QWidget()
        body.setObjectName("root")
        self.setCentralWidget(body)
        page=QVBoxLayout(body)
        page.setContentsMargins(16,12,16,10)
        page.setSpacing(12)
        head=row(page)
        mark=label("")
        mark.setPixmap(icon().pixmap(QSize(37,37)))
        head.addWidget(mark)
        head.addWidget(label("JARVIS","title"))
        self.version=label("  /   DESK     "+APP_VERSION,"dim")
        head.addWidget(self.version)
        head.addStretch()
        self.master=button(head,"Controls on",self.enable,check=True)
        self.master.setChecked(True)
        self.settings_button=button(head,"Settings",self.settings)
        self.overlay_button=button(head,"Compact",self.overlay)
        self.check=label("","alert")
        self.check.setWordWrap(True)
        page.addWidget(self.check)
        self.check.hide()
        middle=row(page,12)
        def panel(width):
            frame=QFrame()
            frame.setObjectName("panel")
            frame.setFixedWidth(width)
            layout=QVBoxLayout(frame)
            layout.setContentsMargins(14,16,14,16)
            layout.setSpacing(10)
            middle.addWidget(frame)
            return frame,layout
        self.left,parts=panel(222)
        parts.addWidget(label("ASSEMBLY","section"))
        self.tree=QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(15)
        self.items=[]
        for node in self.scene.nodes:
            parent=self.tree if node.parent is None else self.items[self.scene.nodes.index(node.parent)]
            self.items.append(QTreeWidgetItem(parent,[node.name]))
        self.tree.expandAll()
        parts.addWidget(self.tree,1)
        self.tree.currentItemChanged.connect(self.select)
        self.target=label("","dim")
        self.target.setWordWrap(True)
        parts.addWidget(self.target)
        self.isolate=button(parts,"Isolate selection   I",lambda:self.command("isolate"),check=True)
        button(parts,"Focus selection   G",lambda:self.command("focus"))
        button(parts,"Restore assembly",lambda:self.command("restore"))
        self.center=QWidget()
        mid=QVBoxLayout(self.center)
        mid.setContentsMargins(0,0,0,0)
        middle.addWidget(self.center,1)
        bar=row(mid,5)
        self.undo=button(bar,"Undo",lambda:self.command("undo"))
        self.redo=button(bar,"Redo",lambda:self.command("redo"))
        bar.addStretch()
        button(bar,"Fit",lambda:self.command("fit"))
        button(bar,"Iso",lambda:self.command("iso"))
        self.precision=button(bar,"Precision",self.toggle_precision,check=True)
        self.lock=button(bar,"Lock",self.toggle_lock,check=True)
        self.view=Viewport(self.scene)
        self.view.command.connect(self.command)
        mid.addWidget(self.view,1)
        self.right,tools=panel(276)
        sub=row(tools)
        sub.addWidget(label("TRACKING","section"))
        sub.addStretch()
        self.preview_button=button(sub,"Preview",self.toggle_preview,check=True)
        self.preview=label("Waiting for camera","dim")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(246,138)
        tools.addWidget(self.preview)
        self.status=label("Starting camera","status")
        tools.addWidget(self.status)
        self.detected=label("No hands","dim")
        tools.addWidget(self.detected)
        self.hint=label("Raise your right index to pan.","dim")
        self.hint.setWordWrap(True)
        tools.addWidget(self.hint)
        self.retry=button(tools,"Reconnect camera",self.restart)
        self.retry.hide()
        self.guide=QScrollArea()
        self.guide.setWidgetResizable(True)
        guide=QWidget()
        tips=QVBoxLayout(guide)
        tips.setContentsMargins(0,10,0,4)
        tips.addWidget(label("GESTURES","section"))
        self.entries={}
        for key,(title,gesture) in GESTURES.items():
            line=row(tips)
            self.entries[key]=label(title)
            line.addWidget(self.entries[key])
            line.addStretch()
            line.addWidget(label(gesture,"dim"))
        tips.addStretch()
        self.guide.setWidget(guide)
        tools.addWidget(self.guide,1)
        self.reverse=button(tools,"Reverse controls   C",lambda:self.direction(False),check=True)
        self.mirror=button(tools,"Mirror motion   M",lambda:self.direction(True),check=True)
        foot=row(page)
        self.telemetry=label("","dim")
        self.notice=label("","alert")
        foot.addWidget(self.telemetry)
        foot.addStretch()
        foot.addWidget(self.notice)
        self.shortcuts=[]
        for key,cmd in {"Z":"undo","Ctrl+Z":"undo","Ctrl+Y":"redo","Y":"redo","I":"isolate",
                        "F":"fit","G":"focus","R":"reset"}.items():
            self.shortcut(key,lambda name=cmd:self.command(name))
        for key,fn in (("Space",self.toggle_lock),("C",lambda:self.direction(False)),
                       ("H",lambda:self.direction(False)),("M",lambda:self.direction(True)),
                       ("P",self.toggle_precision),("D",self.enable),("Q",self.close),
                       ("Esc",self.close),("Tab",self.overlay)):
            self.shortcut(key,fn)
        self.shortcut("N",self.start_check)
        self.apply_profile()
        self.sync()
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.poll)
        if connect:
            self.restart()
            self.timer.start(8)

    def start_check(self):
        if self.stats:
            self.stats.begin()
            self.check.setText(self.stats.prompt())

    def shortcut(self,key,fn):
        shortcut=QShortcut(QKeySequence(key),self)
        shortcut.activated.connect(fn)
        self.shortcuts.append(shortcut)

    def overlay(self):
        self.compact=not self.compact
        if self.compact:
            self.previous_size=self.size()
        for widget in (self.left,self.center,self.guide,self.settings_button,self.reverse,self.mirror,self.version):
            widget.setVisible(not self.compact)
        self.right.setMinimumWidth(276)
        self.right.setMaximumWidth(520 if self.compact else 276)
        self.overlay_button.setText("Expand" if self.compact else "Compact")
        self.setWindowFlag(Qt.WindowStaysOnTopHint,self.compact)
        self.centralWidget().layout().activate()
        self.layout().activate()
        self.show()
        self.resize(QSize(352,392) if self.compact else self.previous_size)

    def sync(self):
        s=self.scene
        self.tree.blockSignals(True)
        self.tree.setCurrentItem(self.items[s.selected])
        self.tree.blockSignals(False)
        self.target.setText("Selected   /   "+s.target.name)
        self.lock.setChecked(self.session.controls.locked)
        self.precision.setChecked(self.session.precision)
        self.isolate.setChecked(s.isolated)
        self.undo.setEnabled(bool(s.history))
        self.redo.setEnabled(bool(s.future))
        self.master.setChecked(self.session.enabled)
        self.master.setText("Controls on" if self.session.enabled else "Controls off")
        self.view.refresh()

    def interrupt(self):
        self.session.reset()
        self.scene.active=None

    def select(self,item,old):
        if item in self.items:
            self.interrupt()
            self.scene.select(self.items.index(item))
            self.sync()

    def command(self,name):
        self.interrupt()
        self.scene.command(name)
        self.sync()

    def toggle_lock(self):
        self.interrupt()
        self.session.controls.locked=not self.session.controls.locked
        self.sync()

    def toggle_precision(self):
        self.interrupt()
        self.session.precision=not self.session.precision
        self.sync()

    def enable(self):
        self.interrupt()
        self.session.enabled=not self.session.enabled
        self.sync()

    def apply_profile(self):
        self.setStyleSheet(stylesheet(self.profile.light))
        self.session.mirror=self.profile.direction
        self.session.gains=self.profile.gains
        self.session.pinch=self.profile.pinch
        self.view.light=self.profile.light
        self.preview_button.setChecked(self.profile.preview)
        self.preview.setVisible(self.profile.preview)
        self.mirror.setChecked(self.profile.direction.reflect)
        self.reverse.setChecked(self.profile.direction.swap)
        self.session.reset(neutral=False)
        self.view.refresh()

    def direction(self,flip):
        d=self.profile.direction
        self.profile.direction=Mirror(d.reflect ^ flip,d.swap ^ (not flip))
        self.apply_profile()
        self.interrupt()
        self.save()

    def toggle_preview(self):
        self.profile.preview=not self.profile.preview
        self.preview.setVisible(self.profile.preview)
        self.preview_button.setChecked(self.profile.preview)
        self.save()

    def consume(self, sample):
        frame,hands,stamp,rate=sample
        now=time.monotonic()
        self.last_frame=now
        fps=self.rate.tick(now)
        s=self.session
        lock=s.controls.locked
        a=s.update(hands,stamp,now,self.scene.scale)
        self.scene.apply(a)
        if a.step or a.x or a.y or a.twist or lock!=s.controls.locked:
            self.sync()
        if self.profile.preview:
            pix=preview(frame,s.hands,s.mirror.reflect,a.name,self.profile.skeleton)
            self.preview.setPixmap(pix.scaled(246,138,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        self.retry.hide()
        state=STATES[a.name]
        if a.name=="rest" and s.controls.locked:
            state="Camera locked"
        if a.name=="rotate" and (not s.controls.grip or s.controls.grip.filtered is None):
            state="Hold fists apart"
        if state!=self.last_state:
            for key,line in self.entries.items():
                line.setStyleSheet("color:#14b58c;font-weight:600" if key==a.name else "")
        self.status.setText(state)
        self.last_state=state
        score=s.tracks.confidence
        count=len(s.hands)
        self.detected.setText(f"{count} hand{'s' if count>1 else ''}   /   Side confidence {score:.0%}" if count else "No reliable hand")
        left,right=s.controls.labels
        msg=f"L   {left}      R   {right}"
        if a.name=="choose":
            msg+=f"     {s.controls.swipe.progress:+.0%}"
        if a.name=="rotate":
            msg="Full assembly   /   Open both fists to release"
        self.hint.setText(msg)
        if self.stats and (a.step or a.x or a.y or a.twist):
            self.view.repaint()
        age=(time.monotonic()-stamp)*1000
        self.telemetry.setText(f"Camera {self.camera}    /    {rate:.0f} fps    /    Tracking {fps:.0f} fps    /    {age:.0f} ms")
        if self.stats is not None:
            try:
                self.stats.record(stamp,a,age,len(s.hands),rate,s.controls.locked)
                self.check.setText(self.stats.prompt())
            except OSError as exc:
                self.check.setText("Report save failed. Check the local JARVIS folder.")
                logger().error("Report save failed %s",exc)
                self.stats=None

    def save(self):
        try:
            self.profile.save(self.camera)
            self.notice.clear()
        except OSError as exc:
            self.notice.setText("Preferences could not be saved")
            logger().warning("Save failed %s",exc)

    def settings(self):
        self.interrupt()
        dialog=QDialog(self)
        dialog.setWindowTitle("JARVIS preferences")
        dialog.setMinimumWidth(410)
        form=QFormLayout(dialog)
        form.setSpacing(13)
        index=QSpinBox()
        index.setRange(0,31)
        index.setValue(self.camera)
        form.addRow("Camera index",index)
        checks={}
        for key,title in (("light","Light appearance"),("preview","Show preview"),("skeleton","Hand skeleton")):
            checks[key]=QCheckBox(title)
            form.addRow(checks[key])
        form.addRow(label("SENSITIVITY   /   PER CAMERA","section"))
        sliders={}
        for key in ("pinch","pan","zoom","orbit","separate","rotate","move","turn"):
            bar=QSlider(Qt.Horizontal)
            bar.setRange(*((15,60) if key=="pinch" else (25,200)))
            sliders[key]=bar
            line=QHBoxLayout()
            line.addWidget(bar)
            value=label("")
            value.setFixedWidth(50)
            line.addWidget(value)
            bar.valueChanged.connect(lambda v,w=value:w.setText(f"{v}%"))
            form.addRow("Pinch threshold" if key=="pinch" else GESTURES[key][0],line)

        def populate(p):
            for key,w in checks.items():
                w.setChecked(getattr(p,key))
            for key,w in sliders.items():
                w.setValue(round(100*(p.pinch if key=="pinch" else p.gains.get(key,1.))))
                w.valueChanged.emit(w.value())
        index.valueChanged.connect(lambda i:populate(Profile.load(i)))
        populate(self.profile)
        buttons=QHBoxLayout()
        button(buttons,"Defaults",lambda:populate(Profile()))
        button(buttons,"Cancel",dialog.reject)
        button(buttons,"Apply",dialog.accept,"active")
        form.addRow(buttons)
        self.timer.stop()
        try:
            if dialog.exec():
                changed=index.value()!=self.camera
                self.camera=index.value()
                if self.stats and changed:
                    self.stats=Qualification(self.camera,self.stats.mode,self.stats.output)
                    self.check.setText(self.stats.prompt())
                p=Profile.load(self.camera) if changed else self.profile
                for k,w in checks.items():
                    setattr(p,k,w.isChecked())
                p.gains={k:w.value()/100 for k,w in sliders.items() if k!="pinch"}
                p.pinch=sliders["pinch"].value()/100
                self.profile=p
                self.apply_profile()
                self.save()
                if changed and self.connected:
                    self.restart()
        finally:
            self.interrupt()
            dialog.deleteLater()
            if self.connected:
                self.timer.start(8)

    def restart(self):
        if self.feed:
            self.feed.close()
        self.interrupt()
        self.rate=Rate()
        self.preview.setText("Connecting…")
        self.status.setText("Starting camera")
        self.last_frame=time.monotonic()
        self.feed=CameraFeed(self.camera)

    def poll(self):
        try:
            data=self.feed.samples.get_nowait()
        except Empty:
            if time.monotonic()-self.last_frame>.45 and not self.retry.isVisible():
                self.status.setText("Waiting for camera")
                self.preview.setText("No live frame")
                self.interrupt()
                self.retry.show()
            return
        if isinstance(data,Exception):
            if self.stats:
                self.stats.failures+=1
            self.status.setText("Camera offline")
            self.preview.setText("Retrying automatically")
            self.detected.setText("")
            self.hint.setText(str(data))
            self.retry.show()
            self.interrupt()
            return
        self.consume(data)

    def closeEvent(self,event):
        self.timer.stop()
        if self.feed:
            self.feed.close()
        if self.stats:
            try:
                self.stats.finish()
            except OSError as exc:
                logger().error("Cannot save desktop report %s",exc)
        super().closeEvent(event)


def main(argv=None):
    parser=argparse.ArgumentParser()
    parser.add_argument("--camera",type=int,choices=range(32),default=camera_index())
    parser.add_argument("--compact",action="store_true")
    parser.add_argument("--qualify",nargs="?",const="guided",choices=("guided","idle","soak"))
    parser.add_argument("--report")
    parser.add_argument("--smoke",action="store_true",help="Offscreen startup check without a camera")
    parser.add_argument("--calibrate",action="store_true",help=argparse.SUPPRESS)
    args=parser.parse_args(argv)
    if args.smoke:
        import os
        os.environ["QT_QPA_PLATFORM"]="offscreen"
    app=QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("JARVIS")
    app.setWindowIcon(icon())
    pix=QPixmap(400,200)
    pix.fill(QColor("#101922"))
    p=QPainter(pix)
    p.drawPixmap(166,30,icon().pixmap(68,68))
    p.setPen(QColor("#75f2c4"))
    p.setFont(QFont("Segoe UI",18,QFont.Bold))
    p.drawText(0,105,400,45,Qt.AlignCenter,"J A R V I S")
    p.setFont(QFont("Segoe UI",10))
    p.drawText(0,145,400,30,Qt.AlignCenter,"Assembly workspace     /     "+APP_VERSION)
    p.end()
    splash=QSplashScreen(pix)
    splash.show()
    app.processEvents()
    win=Window(args.camera,connect=not args.smoke)
    if args.qualify:
        win.stats=Qualification(args.camera,args.qualify,args.report)
        win.check.setText(win.stats.prompt())
        win.check.show()
    if args.smoke:
        QTimer.singleShot(1100,win.close)
    def ready():
        win.show()
        if args.compact:
            win.overlay()
        splash.finish(win)
    QTimer.singleShot(650,ready)
    return app.exec()
