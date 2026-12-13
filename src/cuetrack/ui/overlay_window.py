# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Focus-free always-on-top window. Only the backdrop is translucent."""
from dataclasses import dataclass
from time import monotonic
from cuetrack.ui.cue_feedback import draw_track
from PySide6.QtCore import Qt,QRectF,QPointF,QTimer,QSignalBlocker,QVariantAnimation,QEasingCurve
from PySide6.QtGui import QPainter,QColor,QPainterPath,QTextLayout,QTextOption,QPen
from PySide6.QtWidgets import QWidget,QHBoxLayout,QApplication
from cuetrack.ui.cue_art import button,icon,label,font,INK
from cuetrack.alignment.tracker import units
from cuetrack.ui.overlay_rows import Row,word_spans

PAPER="#FAF7F0"


@dataclass
class Frame:
    blocks:list
    width:int
    scale:float
    height:int
    mark:tuple | None


class Prompter(QWidget):
    def __init__(self,owner):
        flags=Qt.WindowType
        super().__init__(None,flags.Tool|flags.FramelessWindowHint|flags.WindowStaysOnTopHint|flags.WindowDoesNotAcceptFocus)
        self.owner=owner
        self.setWindowTitle("CueTrack · 提词窗")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.bar=QWidget(self)
        layout=QHBoxLayout(self.bar)
        layout.setContentsMargins(12,0,12,0)
        layout.setSpacing(3)
        self.status=label("准备中",12,"#C1C9D4")
        self.status.setFixedWidth(140)
        layout.addSpacing(16)
        layout.addWidget(self.status)
        layout.addStretch()
        self.prev=button("prev","上一句 · 滚轮向上",lambda:owner.step(-1))
        self.play=button("play","开始跟稿",owner.toggle,32,INK,16)
        self.play.setObjectName("round")
        self.next=button("next","下一句 · 滚轮向下",lambda:owner.step(1))
        self.number=label("",12,"#ABB4C2")
        self.number.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.number.setFixedWidth(70)
        for w in (self.prev,self.play,self.next):layout.addWidget(w)
        layout.addStretch()
        layout.addWidget(self.number)
        layout.addWidget(button("start","回到首句",lambda:owner.seek(0),29,size=16))
        layout.addWidget(button("sliders","编辑讲稿和调整样式",owner.open_panel,30))
        layout.addWidget(button("close","暂停并隐藏提词窗",lambda:owner.set_prompt_visible(False),30,size=17))
        self.rows=[]
        self.index=0
        self.meter=0.
        self.hover=False
        self.hide_bar=QTimer(self,interval=350,singleShot=True)
        self.hide_bar.timeout.connect(self.collapse)
        self.wheel=0
        self.mark=None
        self.source=None
        self.phase=1.
        self.motion=QVariantAnimation(self)
        self.motion.setStartValue(0.)
        self.motion.setEndValue(1.)
        self.motion.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.motion.valueChanged.connect(self.tick)
        self.motion.finished.connect(self.finish_motion)
        self.dot=QColor(PAPER)
        self.drag=None
        self.edge=None

    def screen_target(self):
        name=self.owner.prefs["monitor"]
        return next((s for s in QApplication.screens() if s.name()==name),QApplication.primaryScreen())

    def refresh(self):
        o=self.owner
        self.rows=[Row(i,0,len(units(t)),t) for i,t in enumerate(o.script)]
        self.index=min(max(o.location[0],0),max(0,len(self.rows)-1))
        self.set_word(o.location[1])
        self.update_buttons()

    def typeset(self,text,face,limit):
        block=QTextLayout(text,face)
        opts=QTextOption()
        opts.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        opts.setAlignment({"居中":Qt.AlignmentFlag.AlignHCenter,"左对齐":Qt.AlignmentFlag.AlignLeft,
                           "右对齐":Qt.AlignmentFlag.AlignRight}[self.owner.prefs["align"]])
        block.setTextOption(opts)
        block.beginLayout()
        y=0
        while True:
            line=block.createLine()
            if not line.isValid():break
            line.setLineWidth(limit)
            line.setPosition(QPointF(0,y))
            y+=line.height()+self.owner.prefs["leading"]
        block.endLayout()
        return block,y

    def arrange(self,transition=False):
        self.finish_motion()
        # Render two whole sentences. Wrapping is purely visual and never
        # changes the sentence used as the re-entry target.
        g=self.screen_target().geometry()
        o=self.owner
        pref=o.prefs
        width=min(g.width(),max(460,round(g.width()*.62)) if pref["autoWidth"] else pref["width"])
        if pref["autoWidth"] and hasattr(o,"sliders"):
            with QSignalBlocker(o.sliders["width"]):o.sliders["width"].setValue(width)
            o.values["width"].setText(str(width)+" px")
        pair=[r.text for r in self.rows[self.index:self.index+2]] or ["请在文稿库中新建或导入讲稿"]
        budget=max(88,g.height()*.56-68)
        size=o.prefs["size"]
        while True:
            self.blocks=[]
            height=0
            for i,text in enumerate(pair):
                face=font(size,pref["bold"],pref["family"])
                face.setLetterSpacing(face.SpacingType.AbsoluteSpacing,pref["letter"])
                block,h=self.typeset(text,face,width-64)
                self.blocks.append((block,height,h))
                height+=h+pref["gap"]
            height-=pref["gap"]
            if height<=budget:break
            if pref["autoWidth"] and width<g.width()*.91:
                width=min(round(g.width()*.91),width+180)
            elif size>14:size-=2
            else:break
        self.scale=min(1,budget/max(height,1))
        extra=min(max(0,pref["minimum"]-(round(height*self.scale)+24)),max(0,g.height()-90-round(height*self.scale)))
        self.blocks=[(block,y+extra/(2*self.scale),h) for block,y,h in self.blocks]
        self.target=Frame(self.blocks,width,self.scale,round(height*self.scale)+24+extra,None)
        if transition:return
        self.text_h=self.target.height
        self.setGeometryForState(width)
        if o.isVisible() and not o.manual and o.prefs["dy"]==0 and o.y()<self.geometry().bottom()+8:
            o.center()

    def setGeometryForState(self,width=None):
        g=self.screen_target().geometry()
        width=width or self.width()
        controls=self.hover or not self.owner.running or bool(self.owner.activity.stage)
        h=self.text_h+(47 if controls else 0)
        x=max(g.left(),min(g.right()+1-width,g.left()+(g.width()-width)//2+self.owner.prefs["dx"]))
        y=g.top()+max(0,self.owner.prefs["dy"])
        self.setGeometry(x,min(y,g.bottom()+1-h),width,h)
        self.bar.setGeometry(0,self.text_h,width,43)
        self.bar.setVisible(controls)
        self.update()

    def update_buttons(self,transition=False):
        total=len(self.rows)
        self.number.setText(f"{self.index+1 if total else 0} / {total}")
        self.prev.setEnabled(self.index>0)
        self.next.setEnabled(self.index+1<total)
        self.play.setEnabled(total>0)
        self.arrange(transition)
        self.update()

    def update_state(self,text,active):
        self.status.setText(text)
        waiting=self.owner.waiting
        self.play.setIcon(icon("close" if waiting else "pause" if active else "play",INK,16))
        tip=("取消自动开始" if waiting else "暂停跟稿" if active else
             "就绪后自动跟稿" if self.owner.activity.stage else "开始或继续跟稿")
        self.play.setToolTip(tip)
        self.play.setAccessibleName(tip)
        self.dot=QColor("#9FD5B7" if active or self.owner.audio.ready else "#F1BD74")
        self.setGeometryForState()

    def set_level(self,level):
        self.meter=level
        self.update()

    def move_to(self,index,line=-1,offset=0):
        """Commit immediately. Only the presentation interpolates between sentences."""
        if self.index==index:
            self.set_word(offset if line==index else 0)
            return
        self.finish_motion()
        if line==self.index:self.set_word(offset)
        old=Frame(self.blocks,self.width(),self.scale,self.text_h,self.mark)
        step=index-self.index
        self.index=index
        self.mark=None
        self.update_buttons(transition=True)
        self.set_word(offset if line==index else 0)
        self.source=old
        self.step=step
        self.phase=0.
        duration=self.owner.prefs["duration"]
        if not duration:
            self.finish_motion()
            return
        self.motion.setDuration(duration if abs(step)==1 else min(duration,170))
        self.motion.start()
        self.tick(0.)

    def set_word(self,offset):
        spans=word_spans(self.rows[self.index].text) if offset and self.rows else ()
        self.mark=spans[offset-1] if 0<offset<=len(spans) else None
        self.update()

    def tick(self,value):
        if not self.source:return
        self.phase=float(value)
        a,b=self.source,self.target
        self.text_h=round(a.height+(b.height-a.height)*self.phase)
        self.setGeometryForState(round(a.width+(b.width-a.width)*self.phase))

    def finish_motion(self):
        if self.source:
            self.motion.stop()
            self.tick(1.)
            self.source=None

    def paint_line(self,p,frame,i,y,alpha=1.,focus=None,mark=None):
        if i>=len(frame.blocks) or alpha<=0:return
        block,_,h=frame.blocks[i]
        scale=frame.scale
        if y>=self.text_h or y+h*scale<0:return
        p.save()
        p.setOpacity(alpha)
        p.translate(self.width()/2,y)
        p.scale(scale,scale)
        x=-(frame.width-64)/2
        prefs=self.owner.prefs
        if prefs["shadow"]:
            p.setPen(QColor(0,0,0,160))
            block.draw(p,QPointF(x,1))
        col=QColor(self.owner.prefs["color"])
        if focus is None:focus=1. if i==0 else 0.
        preview=QColor(prefs["previewColor"])
        col=QColor(*(round(a*focus+b*(1-focus)) for a,b in zip(col.getRgb(),preview.getRgb())))
        p.setPen(col)
        if mark is None or not (prefs["highlight"] or prefs["dim"]):
            block.draw(p,QPointF(x,0))
        else:
            # Paint the active word with an explicit clip. This also works
            # across font fallback runs and ligatures without changing metrics.
            start,end=mark
            marker=QPainterPath()
            read=QPainterPath()
            for n in range(block.lineCount()):
                ln=block.lineAt(n)
                lo=ln.textStart()
                hi=lo+ln.textLength()
                if lo>=end:break
                if prefs["dim"] and lo<start:
                    left=ln.cursorToX(lo)[0]
                    right=ln.cursorToX(min(start,hi))[0]
                    read.addRect(QRectF(x+left-2,ln.y(),max(0,right-left+2),ln.height()+1))
                if hi<=start or not prefs["highlight"]:continue
                x1=ln.cursorToX(max(start,lo))[0]
                x2=ln.cursorToX(min(end,hi))[0]
                marker.addRoundedRect(QRectF(x+min(x1,x2)-.5,ln.y(),abs(x2-x1)+1,ln.height()),4,4)
            full=QPainterPath()
            full.addRect(QRectF(x-8,-4,frame.width-48,h+8))
            for shape,ink in ((full.subtracted(read).subtracted(marker),col),
                              (read.subtracted(marker),QColor(prefs["readColor"])),
                              (marker,QColor(prefs["markerInk"]))):
                p.save()
                p.setClipPath(shape,Qt.ClipOperation.IntersectClip)
                if shape is marker:p.fillPath(marker,QColor(prefs["marker"]))
                p.setPen(ink)
                block.draw(p,QPointF(x,0))
                p.restore()
        p.restore()

    def paint_text(self,p):
        p.save()
        p.setClipRect(0,0,self.width(),self.text_h)
        a,b=self.source,self.target
        def pair(frame,alpha,mark):
            for i,(_,top,h) in enumerate(frame.blocks):
                self.paint_line(p,frame,i,12+top*frame.scale,alpha,mark=mark if not i else None)
        if not a:
            pair(b,1.,self.mark)
        elif abs(self.step)>1:
            # Jump straight to a confirmed re-entry without sweeping past unrelated lines.
            pair(a,max(0,1-2*self.phase),a.mark)
            pair(b,max(0,2*self.phase-1),self.mark)
        else:
            # Treat backward navigation as the forward transition played in reverse.
            forward=self.step>0
            first,last=(a,b) if forward else (b,a)
            t=self.phase if forward else 1-self.phase
            oldmark,newmark=(a.mark,self.mark) if forward else (self.mark,a.mark)
            if newmark:oldmark=None
            start=first.blocks[1][1]*first.scale
            dest=last.blocks[0][1]*last.scale
            y=12+start*(1-t)+dest*t
            self.paint_line(p,first,0,12+first.blocks[0][1]*first.scale-start*t,1-t*t,mark=oldmark)
            # Normal turns use a single moving text layout. If an exceptionally
            # long pair forced a reflow, blend the two layouts at the same origin.
            if first.width==last.width and first.scale==last.scale and first.blocks[1][0].font()==last.blocks[0][0].font():
                self.paint_line(p,last,0,y,focus=t,mark=newmark)
            else:
                self.paint_line(p,first,1,y,1-t,focus=t)
                self.paint_line(p,last,0,y,t,focus=t,mark=newmark)
            if len(last.blocks)>1:
                self.paint_line(p,last,1,y+last.blocks[1][1]*last.scale-dest,t)
        p.restore()

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        area=QRectF(self.rect()).adjusted(.5,.5,-.5,-.5)
        top=self.owner.prefs["dy"]==0
        path=QPainterPath()
        radius=self.owner.prefs["radius"]
        path.addRoundedRect(area.adjusted(0,-radius-1 if top else 0,0,0),radius,radius)
        bg=QColor(self.owner.prefs["backdrop"])
        bg.setAlphaF(max(1/255,self.owner.prefs["opacity"]/100))
        p.fillPath(path,bg)
        p.setPen(QPen(QColor(255,255,255,43),1))
        p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        center=12+(self.blocks[0][1]+self.blocks[0][2]/2)*self.scale
        self.paint_text(p)
        p.setPen(Qt.PenStyle.NoPen)
        if not self.bar.isHidden():
            p.save()
            p.setClipRect(0,self.text_h,self.width(),48)
            p.fillPath(path,QColor(24,23,21,200))
            p.restore()
            loading=self.owner.activity
            if loading.stage:
                draw_track(p,QRectF(16,self.text_h,self.width()-32,2),loading.fraction,monotonic(),True)
            else:
                p.fillRect(16,self.text_h,self.width()-32,1,QColor(255,255,255,36))
            p.setBrush(self.dot)
            p.drawEllipse(QPointF(18,self.text_h+22),3.5,3.5)
        if self.owner.running:
            p.setBrush(self.dot)
            for j,v in enumerate((.5,1,.65)):
                h=3+(3+self.meter*13)*v
                p.drawRoundedRect(QRectF(self.width()-23+j*4,center-h/2,2.5,h),1.25,1.25)
        p.end()

    def collapse(self):
        self.hover=False
        self.setGeometryForState()

    def enterEvent(self,event):
        self.hide_bar.stop()
        self.hover=True
        self.setGeometryForState()

    def leaveEvent(self,event):
        if self.drag is None:self.hide_bar.start()

    def mouseDoubleClickEvent(self,event):
        self.edge=None
        self.drag=None
        self.owner.open_panel()

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            if min(event.position().x(),self.width()-event.position().x())<=10:
                self.edge=(event.globalPosition().x(),self.width(),1 if event.position().x()>10 else -1)
            else:self.drag=event.globalPosition().toPoint()-self.pos()
        elif event.button()==Qt.MouseButton.RightButton:
            self.owner.open_panel()

    def mouseReleaseEvent(self,event):
        if self.drag is not None or self.edge is not None:self.owner.persist()
        self.edge=None
        self.drag=None
        if not self.underMouse():self.hide_bar.start()

    def mouseMoveEvent(self,event):
        if self.edge:
            x,w,sign=self.edge
            self.owner.sliders["width"].setValue(round(w+sign*2*(event.globalPosition().x()-x)))
            return
        if self.drag is None:
            edge=min(event.position().x(),self.width()-event.position().x())<=10
            self.setCursor(Qt.CursorShape.SizeHorCursor if edge else Qt.CursorShape.ArrowCursor)
            return
        pos=event.globalPosition().toPoint()-self.drag
        g=self.screen_target().geometry()
        dx=pos.x()-(g.left()+(g.width()-self.width())//2)
        dy=max(0,min(g.height()-self.height(),pos.y()-g.top()))
        self.owner.prefs.update(dx=0 if abs(dx)<12 else dx,dy=0 if dy<10 else dy)
        self.setGeometryForState()

    def wheelEvent(self,event):
        self.wheel+=event.angleDelta().y()
        if abs(self.wheel)>=120:
            step=-1 if self.wheel>0 else 1
            self.wheel=0
            if event.modifiers() & Qt.KeyboardModifier.Control:
                slider=self.owner.sliders["size"]
                slider.setValue(slider.value()-step*2)
            else:self.owner.step(step)
        event.accept()

    def closeEvent(self,e):
        if not self.owner.exiting:
            e.ignore()
            self.owner.set_prompt_visible(False)
