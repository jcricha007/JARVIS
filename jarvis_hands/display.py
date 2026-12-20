"""Qt display primitives. No camera ownership or gesture interpretation."""
import cv2
import numpy as np
from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QImage, QPolygonF, QPixmap, QIcon, QFont
from PySide6.QtWidgets import QWidget


def icon(size=128):
    pix = QPixmap(size,size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size/100,size/100)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#123535"))
    p.drawRoundedRect(QRectF(0,0,100,100),22,22)
    p.setPen(QPen(QColor("#75f2c4"),7,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    p.drawPolyline(QPolygonF([QPointF(x,y) for x,y in
                             [(23,34),(50,18),(77,34),(77,66),(50,82),(23,66),(23,53)]]))
    p.drawPolyline(QPolygonF([QPointF(x,y) for x,y in [(40,43),(57,43),(57,61),(48,66),(39,61)]]))
    p.end()
    return QIcon(pix)


def image(bgr):
    a=np.ascontiguousarray(bgr)
    return QImage(a.data,a.shape[1],a.shape[0],a.strides[0],QImage.Format_BGR888).copy()


def preview(frame,hands,mirror,mode,skeleton=True):
    buf=cv2.resize(cv2.flip(frame,1) if mirror else frame,(512,288))
    def pixel(pt):
        return int(pt[0]*512),int(pt[1]*288*frame.shape[1]/frame.shape[0])
    if mode in ("separate","rotate") and len(hands)==2:
        pts=[pixel((h.x,h.y)) for h in hands]
        cv2.line(buf,*pts,(82,198,255) if mode=="rotate" else (189,243,108),3,cv2.LINE_AA)
    for h in hands:
        color=(198,244,103) if h.side=="Left" else (255,208,124)
        if skeleton and len(h.landmarks)==21:
            pts=np.array([pixel(v) for v in h.landmarks],np.int32)
            for chain in ([0,1,2,3,4],[0,5,6,7,8],[5,9,10,11,12],[9,13,14,15,16],[13,17,18,19,20],[17,0]):
                cv2.polylines(buf,[pts[chain]],False,color,2,cv2.LINE_AA)
            for i,pt in enumerate(pts):
                cv2.circle(buf,pt,5 if i in (4,8,12,16,20) else 3,(240,250,250),-1,cv2.LINE_AA)
        x,y=pixel((h.x,h.y))
        cv2.circle(buf,(x,y),13,(29,35,32),-1,cv2.LINE_AA)
        cv2.putText(buf,h.side[:1],(x-6,y+6),cv2.FONT_HERSHEY_SIMPLEX,.52,color,2,cv2.LINE_AA)
    return QPixmap.fromImage(image(buf))


class Viewport(QWidget):
    command=Signal(str)
    def __init__(self, scene):
        super().__init__()
        self.scene=scene
        self.light=False
        self.cube=[]
        self.setMinimumSize(340,360)
        self.setToolTip("Click a cube face for a standard view. Double-click to fit.")
        self.cache=None

    def refresh(self):
        self.cache=None
        self.update()

    def mouseDoubleClickEvent(self,event):
        self.command.emit("fit")

    def mousePressEvent(self,event):
        for poly,cmd in self.cube:
            if poly.containsPoint(event.position(),Qt.OddEvenFill):
                self.command.emit(cmd)
                return

    def raster(self,w,h):
        scene=self.scene
        buf=np.empty((h,w,3),np.uint8)
        buf[:]=(246,244,240) if self.light else (31,25,19)
        grid=(222,220,215) if self.light else (46,37,28)
        buf[h//2%32::32, w//2%32::32]=grid
        faces, colors=scene.faces()
        normals=np.cross(faces[:,1]-faces[:,0],faces[:,2]-faces[:,1])
        normals/=np.maximum(np.linalg.norm(normals,axis=1)[:,None],1e-12)
        lighting=.60+.40*np.maximum(0,normals@[-.42,-.55,.71])
        colors=(lighting[:,None]*colors).astype(np.uint8).tolist()
        scale=min(w,h)/600
        pixels=np.rint((faces[:,:,:2]*205*scene.scale+scene.pan)*scale+[w/2,h/2]).astype(np.int32)
        order=np.argsort(faces[:,:,2].mean(axis=1))
        for i in order:
            cv2.fillConvexPoly(buf,pixels[i],colors[i],cv2.LINE_AA)
        return image(buf)

    def paintEvent(self,event):
        w,h=self.width(),self.height()
        if self.cache is None or self.cache.width()!=w or self.cache.height()!=h:
            self.cache=self.raster(w,h)
        p=QPainter(self)
        p.drawImage(0,0,self.cache)
        p.setRenderHint(QPainter.Antialiasing)
        self.cube=[]
        p.setFont(QFont("Segoe UI",8,QFont.DemiBold))
        for name,vertices,fill in (
            ("top",[(0,16),(29,0),(58,16),(29,32)],"#699992"),
            ("front",[(0,16),(29,32),(29,65),(0,49)],"#345967"),
            ("side",[(29,32),(58,16),(58,49),(29,65)],"#24404b")):
            poly=QPolygonF([QPointF(w-85+x,25+y) for x,y in vertices])
            self.cube.append((poly,name))
            p.setBrush(QColor(fill))
            p.setPen(QPen(QColor("#abcdcb"),1))
            p.drawPolygon(poly)
            p.setPen(QColor("white"))
            p.drawText(poly.boundingRect(),Qt.AlignCenter,name[0].upper())
        p.setPen(QColor("#38625b" if self.light else "#9bb1c0"))
        p.drawText(20,h-18,f"{self.scene.scale:.2f}×    /    {self.scene.spread:.0%} exploded")
        p.drawText(w-98,h-18,"F   Fit view")
        p.end()
