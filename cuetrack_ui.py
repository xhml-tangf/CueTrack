# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""CueTrack Windows desktop. Run with the project's pythonw.exe."""
import ctypes
import sqlite3
from datetime import datetime
from cue_library import Library,display_title
import json
import os
from pathlib import Path
import sys
from PySide6.QtCore import Qt,QTimer,QSize,QSignalBlocker
from PySide6.QtGui import QColor,QIcon,QKeySequence,QShortcut,QPainter,QPen,QTextCursor
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QFrame,QHBoxLayout,QVBoxLayout,
    QPushButton,QComboBox,QSlider,QTextEdit,QFileDialog,QColorDialog,QMessageBox,QLineEdit,QListWidget,QListWidgetItem,QMenu,QSizeGrip)
from PySide6.QtNetwork import QLocalServer,QLocalSocket
from cue_art import label,button,font,icon,pix,ACCENT,INK
from overlay_rows import split_script
from overlay_audio import LocalAudio,ROOT,microphones
from overlay_window import Prompter
from cue_appearance import Appearance,STYLE_DEFAULTS,RANGES,COLORS,PAINT

PREFS=ROOT/".local"/"window.json"
SAMPLE="""大家好，今天我们聊聊怎么让每个人都能参与会议。
How can we make it easier for everyone to speak up?

有时候，一个简单的改变就够了。
比如，在开始讨论之前，给大家一分钟，先把想法写下来。
Then we can take turns sharing our ideas.
这样，即使是不太习惯即兴发言的人，也有机会表达自己的看法。"""
DEFAULTS=dict(**STYLE_DEFAULTS,lang="mix",device="",active=0,manual=False,
              panelX=0,panelY=0,panelW=1090,panelH=650)

STYLE="""
QWidget {color:#26241F;outline:none}
QPushButton {border:none;background:transparent;padding:0;border-radius:6px}
QPushButton:hover {background:rgba(122,106,83,24)}
QPushButton:pressed {background:rgba(122,106,83,40)}
QPushButton:disabled {color:#A6A29B}
QPushButton#primary,QPushButton#round {background:#262520;color:#FFFEFA;font-weight:600}
QPushButton#round {background:#FCFAF4;border-radius:16px}
QPushButton#round:hover {background:#DFDCD3}
QPushButton#primary:hover {background:#443F39}
QPushButton#primary:disabled {background:#D4D0C9;color:#FFFEFA}
QPushButton#primary {font-size:15px;border-radius:8px}
QPushButton#quiet {border:1px solid #DDD9D1;background:#FFF;border-radius:6px;padding:0 10px;font-size:13px}
QPushButton#quiet:hover {background:#F7F5F1}
QPushButton#link {color:#615E58;padding:3px 6px;font-size:13px}
QPushButton#link:checked {color:#933A20;background:#F5EBE5}
QTextEdit,QLineEdit {background:transparent;color:#2E2C27;border:none;padding:0;selection-background-color:#EFD4C6;selection-color:#28231D}
QLineEdit#search {border-radius:6px;background:#EAE8E3;color:#403C36;padding:3px 9px;font-size:13px}
QListWidget {border:none;background:transparent;outline:none}
QListWidget::item {border-radius:7px;margin:2px 0}
QListWidget::item:selected {background:#FFF}
QListWidget::item:hover:!selected {background:#EBE9E4}
QSlider::groove:horizontal {height:4px;background:#E3E0D9;border-radius:2px}
QSlider::sub-page:horizontal {background:#514D46;border-radius:2px}
QSlider::handle:horizontal {background:#FFF;border:1px solid #8C887E;width:14px;height:14px;margin:-6px 0;border-radius:8px}
QComboBox {background:#FFF;color:#46433C;border:1px solid #E0DDD6;border-radius:6px;padding:6px 26px 6px 10px;font-size:13px}
QComboBox:hover {border-color:#99958D}
QComboBox:disabled {color:#9C9891}
QComboBox::drop-down {border:none;width:1px}
QComboBox QAbstractItemView {background:white;selection-background-color:#EEEAE2;selection-color:#312F2B;color:#282520;outline:none;border:1px solid #DAD6CE}
QComboBox QAbstractItemView::item {min-height:34px;padding-left:7px}
QScrollBar:vertical {background:transparent;width:8px;margin:4px 0}
QScrollBar::handle:vertical {background:#D3CFC7;min-height:30px;border-radius:3px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
QToolTip {background:#2A2925;color:#FFF;border:0;padding:5px}
QMessageBox, QColorDialog, QFileDialog {background:#FAF9F7}
QMessageBox QPushButton {background:#E8E5E0;padding:7px 14px}
"""


def layout(cls,host=None,margin=(0,0,0,0),spacing=0):
    box=cls(host) if host else cls()
    box.setContentsMargins(*margin)
    box.setSpacing(spacing)
    return box


def action(text,callback,style="link",glyph=None):
    b=QPushButton(text)
    b.setObjectName(style)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    if glyph:b.setIcon(icon(glyph,"#615E58",16))
    b.clicked.connect(callback)
    return b


class Combo(QComboBox):
    def paintEvent(self,event):
        super().paintEvent(event)
        p=QPainter(self)
        p.drawPixmap(self.width()-26,(self.height()-15)//2,pix("down",15,"#69645E"))
        p.end()


def line(vertical=False):
    w=QFrame()
    w.setStyleSheet("background:#E6E3DC")
    if vertical:w.setFixedWidth(1)
    else:w.setFixedHeight(1)
    return w


def load_prefs(path):
    data=DEFAULTS.copy()
    try:
        raw=json.loads(path.read_text(encoding="utf8"))
        for k,default in DEFAULTS.items():
            if type(raw.get(k)) is type(default):data[k]=raw[k]
        for k,(lo,hi) in RANGES.items():
            data[k]=max(lo,min(hi,data[k]))
        for key in PAINT:
            if not QColor.isValidColorName(data[key]):data[key]=DEFAULTS[key]
        if data["align"] not in ("左对齐","居中","右对齐"):data["align"]="居中"
        if "autoWidth" not in raw and data["width"]!=980:data["autoWidth"]=False
        if data["lang"] not in ("zh","en","mix"):data["lang"]="mix"
        if raw.get("remember") and isinstance(raw.get("draft"),str):data["draft"]=raw["draft"]
    except (ValueError,OSError,AttributeError):pass
    return data


class Panel(QWidget,Appearance):
    def __init__(self,path=PREFS,preheat=True):
        super().__init__(None,Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint)
        self.path=path
        self.prefs=load_prefs(path)
        self.exiting=False
        self.waiting=False
        self.running=False
        self.pending_preview=None
        self.audio=LocalAudio(self)
        self.location=(0,0)
        self.error_dialog=None
        self.setWindowTitle("CueTrack · 提词控制台")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        screen=QApplication.primaryScreen()
        geo=screen.availableGeometry()
        self.manual=self.prefs["manual"]
        self.auto_placing=False
        self.setMinimumSize(798,490)
        self.resize(min(1090,geo.width()-12),min(650,max(490,geo.height()-220)))
        self.prompt=Prompter(self)
        self.build()
        self.audio.message.connect(self.event_message)
        self.audio.error.connect(self.failure)
        self.audio.level.connect(self.prompt.set_level)
        self.save_timer=QTimer(self,interval=260,singleShot=True)
        self.save_timer.timeout.connect(self.persist)
        self.edit_timer=QTimer(self,interval=90,singleShot=True)
        self.edit_timer.timeout.connect(self.apply_script)
        self.library=Library(path.with_name("scripts.sqlite3"))
        self.write_timer=QTimer(self,interval=340,singleShot=True)
        self.write_timer.timeout.connect(self.save_doc)
        self.editor.textChanged.connect(self.edited)
        self.title.textChanged.connect(self.dirty)
        rows=self.library.listing()
        if not rows:
            draft=self.prefs.pop("draft",None)
            key=self.library.add("上次的讲稿" if draft else "让每个人都能参与会议",draft or SAMPLE)
        else:
            key=next((r["id"] for r in rows if r["id"]==self.prefs["active"]),rows[0]["id"])
        self.load_doc(key)
        self.update_color()
        self.set_status("正在预热模型" if preheat else "准备就绪")
        self.restore_geometry()
        self.prompt.show()
        self.prompt.raise_()
        self.pinned=QTimer(self,interval=1800)
        self.pinned.timeout.connect(self.keep_top)
        self.pinned.start()
        screen.geometryChanged.connect(self.display_changed)
        QApplication.instance().primaryScreenChanged.connect(self.display_changed)
        QShortcut(QKeySequence("Ctrl+Return"),self,activated=self.toggle)
        QShortcut(QKeySequence("Ctrl+N"),self,activated=self.new_doc)
        QShortcut(QKeySequence("Ctrl+O"),self,activated=self.import_text)
        QShortcut(QKeySequence("Escape"),self,activated=self.fold)
        if preheat:QTimer.singleShot(80,self.audio.launch)

    def build(self):
        root=layout(QVBoxLayout,self,(1,1,1,1))
        head=layout(QHBoxLayout,margin=(19,9,12,9),spacing=8)
        logo=QLabel()
        logo.setPixmap(pix("brand",26))
        name=label("CueTrack")
        name.setFont(font(20,True,"Georgia"))
        head.addWidget(logo)
        head.addWidget(name)
        head.addStretch()
        self.state=label("",12,"#76726B")
        head.addWidget(self.state)
        self.release=action("释放显存",self.release_model)
        self.release.setToolTip("卸载本地识别模型，下次开始时再预热")
        head.addWidget(self.release)
        head.addSpacing(12)
        head.addWidget(button("min","收起控制台，保留提词窗",self.fold,32,INK))
        head.addWidget(button("close","退出 CueTrack",self.quit_app,32,INK))
        root.addLayout(head)
        root.addWidget(line())
        mid=layout(QHBoxLayout)
        self.sidebar=QWidget()
        self.sidebar.setFixedWidth(235)
        left=layout(QVBoxLayout,self.sidebar,(13,20,13,14),11)
        row=layout(QHBoxLayout,margin=(5,0,0,0),spacing=4)
        row.addWidget(label("文稿库",17,bold=True))
        self.total=label("",13,"#807C74")
        row.addWidget(self.total)
        row.addStretch()
        self.load_btn=button("folder","导入文稿 · Ctrl+O",self.import_text,30,INK)
        self.new_btn=button("add","新建文稿 · Ctrl+N",self.new_doc,30,INK,21)
        row.addWidget(self.load_btn)
        row.addWidget(self.new_btn)
        left.addLayout(row)
        self.search=QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("搜索文稿")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon("search","#89857E",16),QLineEdit.ActionPosition.LeadingPosition)
        self.search.setFixedHeight(33)
        self.search.textChanged.connect(self.list_docs)
        left.addWidget(self.search)
        self.docs=QListWidget()
        self.docs.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.docs.itemClicked.connect(self.choose)
        self.docs.itemActivated.connect(self.choose)
        left.addWidget(self.docs,1)
        self.archive_btn=action(" 已归档",self.show_archive,glyph="archive")
        left.addWidget(self.archive_btn,0,Qt.AlignmentFlag.AlignLeft)
        mid.addWidget(self.sidebar)
        mid.addWidget(line(True))
        content=layout(QVBoxLayout)
        toolbar=layout(QHBoxLayout,margin=(28,13,21,10),spacing=5)
        self.count=label("",12,"#77736B")
        self.saved=label("",12,"#77736B")
        toolbar.addWidget(self.saved)
        toolbar.addWidget(self.count)
        toolbar.addStretch()
        self.prompt_btn=action("隐藏提词窗",lambda:self.set_prompt_visible(not self.prompt.isVisible()))
        toolbar.addWidget(self.prompt_btn)
        self.load_text=action(" 导入",self.import_text,glyph="folder")
        toolbar.addWidget(self.load_text)
        self.style_toggle=action(" 提词样式",self.show_style,glyph="sliders")
        self.style_toggle.setCheckable(True)
        toolbar.addWidget(self.style_toggle)
        toolbar.addWidget(button("export","导出为 TXT",self.export_text,30,INK,17))
        self.archive_one=button("archive","归档当前文稿",self.archive_doc,30,INK,17)
        toolbar.addWidget(self.archive_one)
        content.addLayout(toolbar)
        carrier=layout(QHBoxLayout)
        page=layout(QVBoxLayout,margin=(36,15,29,19),spacing=17)
        self.title=QLineEdit()
        self.title.setPlaceholderText("未命名文稿")
        self.title.setFont(font(25,True))
        self.title.setFixedHeight(43)
        self.title.setAccessibleName("文稿标题")
        page.addWidget(self.title)
        self.editor=QTextEdit()
        self.editor.setAcceptRichText(False)
        f=font(18)
        f.setLetterSpacing(f.SpacingType.AbsoluteSpacing,.25)
        self.editor.setFont(f)
        self.editor.document().setDocumentMargin(0)
        self.editor.setPlaceholderText("在这里输入或粘贴讲稿…")
        self.editor.setTabChangesFocus(True)
        self.editor.setMinimumWidth(195)
        self.editor.setAccessibleName("提词讲稿")
        page.addWidget(self.editor,1)
        actions=layout(QHBoxLayout,spacing=7)
        self.restart=action(" 从头开始",lambda:self.seek(0),glyph="start")
        self.from_here=action(" 从光标处开始",self.from_cursor,glyph="pin")
        actions.addWidget(self.restart)
        actions.addWidget(self.from_here)
        actions.addStretch()
        self.progress_text=label("",12,"#817C74")
        actions.addWidget(self.progress_text)
        page.addLayout(actions)
        carrier.addLayout(page,1)
        self.build_styles(carrier,action,line,layout)
        content.addLayout(carrier,1)
        content.addWidget(line())
        bottom=layout(QHBoxLayout,margin=(24,16,24,16),spacing=10)
        self.lang=Combo()
        for text,code in [("中英混读","mix"),("中文","zh"),("英文","en")]:
            self.lang.addItem(text,code)
        self.lang.setFixedWidth(110)
        self.lang.setCurrentIndex(max(0,self.lang.findData(self.prefs["lang"])))
        self.device=Combo()
        self.device.setMinimumWidth(102)
        self.device.setMaximumWidth(220)
        self.device.addItem(icon("mic",INK,15),"系统默认麦克风",None)
        try:
            for n,text in microphones():self.device.addItem(icon("mic",INK,15),text,n)
        except Exception:pass
        self.device.setCurrentIndex(max(0,self.device.findText(self.prefs["device"])))
        for title,combo in (("识别语言",self.lang),("麦克风",self.device)):
            combo.setFixedHeight(36)
            combo.setAccessibleName(title)
            combo.currentIndexChanged.connect(self.persist)
            bottom.addWidget(combo)
        bottom.addStretch()
        self.fold_btn=action("收起面板",self.fold)
        bottom.addWidget(self.fold_btn)
        self.start_btn=action(" 开始跟稿",self.toggle,"primary")
        self.start_btn.setFixedSize(144,42)
        self.start_btn.setToolTip("Ctrl + Enter")
        self.start_btn.setIconSize(QSize(17,17))
        bottom.addWidget(self.start_btn)
        content.addLayout(bottom)
        mid.addLayout(content,1)
        root.addLayout(mid,1)
        self.grip=QSizeGrip(self)
        self.grip.setFixedSize(18,18)
        self.grip.setToolTip("拖动调整文稿库大小")

    def show_style(self,checked):
        self.drawer.setVisible(checked)
        self.sidebar.setVisible(not checked or self.width()>=942)

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect=self.rect().adjusted(0,0,-1,-1)
        p.setPen(QPen(QColor("#CFCBC3"),1))
        p.setBrush(QColor("#FFFEFC"))
        p.drawRoundedRect(rect,10,10)
        if self.sidebar.isVisible():
            p.setClipRect(self.sidebar.geometry())
            p.setBrush(QColor("#F5F4F0"))
            p.drawRoundedRect(rect,10,10)
        p.end()

    def resizeEvent(self,event):
        if not hasattr(self,"grip"):return
        self.grip.move(self.width()-19,self.height()-19)
        self.grip.raise_()
        self.sidebar.setVisible(self.drawer.isHidden() or self.width()>=942)
        if hasattr(self,"save_timer") and self.isVisible() and not self.auto_placing:
            self.manual=True
            self.save_timer.start()

    def moveEvent(self,event):
        if hasattr(self,"save_timer") and self.isVisible() and not self.auto_placing and not self.isMinimized():
            self.manual=True
            self.save_timer.start()

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and event.position().y()<53:
            self.windowHandle().startSystemMove()

    def reset_panel(self):
        self.manual=False
        self.center()

    def center(self):
        if self.manual:return
        self.auto_placing=True
        g=QApplication.primaryScreen().availableGeometry()
        top=g.top()+12
        if self.prompt.screen_target()==QApplication.primaryScreen() and not self.prefs["dy"]:
            top=max(top,self.prompt.geometry().bottom()+16)
        self.resize(min(1090,g.width()-20),min(650,max(490,g.bottom()-top-14)))
        y=min(max(top,g.center().y()-self.height()//2),g.bottom()-self.height()-10)
        self.move(g.center().x()-self.width()//2,max(g.top(),y))
        self.auto_placing=False
        self.save_timer.start()

    def restore_geometry(self):
        x,y,w,h=[self.prefs["panel"+k] for k in "XYWH"]
        if self.manual:
            for s in QApplication.screens():
                g=s.availableGeometry()
                if g.contains(x+w//2,y+h//2):
                    self.auto_placing=True
                    self.resize(min(w,g.width()),min(h,g.height()))
                    self.move(max(g.left(),min(x,g.right()-self.width()+1)),
                              max(g.top(),min(y,g.bottom()-self.height()+1)))
                    self.auto_placing=False
                    return
        self.reset_panel()

    def display_changed(self,*args):
        self.prompt.refresh()
        self.restore_geometry()

    def set_prompt_visible(self,visible):
        if not visible:
            if self.running or self.waiting:self.stop()
            if not self.isVisible():self.open_panel()
        self.prompt.setVisible(visible)
        self.prompt_btn.setText("隐藏提词窗" if visible else "显示提词窗")

    def release_model(self):
        if self.running or self.waiting:return
        self.audio.shutdown()
        self.set_status("模型已释放")

    def persist(self,*args):
        data=self.prefs
        data.update(lang=self.lang.currentData(),device=self.device.currentText())
        if hasattr(self,"grip") and self.isVisible() and not self.isMinimized():
            data.update(manual=self.manual,panelX=self.x(),panelY=self.y(),panelW=self.width(),panelH=self.height())
        save=dict(data)
        try:
            self.path.parent.mkdir(exist_ok=True,parents=True)
            tmp=self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(save,ensure_ascii=False),encoding="utf8")
            tmp.replace(self.path)
        except OSError:self.state.setText("本地设置未保存")

    def list_docs(self,*args):
        self.docs.clear()
        rows=self.library.listing(query=self.search.text())
        self.total.setText(str(len(rows)))
        for doc in rows:
            key=doc["id"]
            item=QListWidgetItem()
            item.setSizeHint(QSize(0,69))
            item.setData(Qt.ItemDataRole.UserRole,key)
            self.docs.addItem(item)
            host=QWidget()
            host.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            v=layout(QVBoxLayout,host,(13,10,9,10),3)
            title=display_title(doc["title"],doc["body"])
            name=label("",14,ACCENT if key==self.key else INK,True)
            name.setTextFormat(Qt.TextFormat.PlainText)
            name.setText(name.fontMetrics().elidedText(title,Qt.TextElideMode.ElideRight,177))
            v.addWidget(name)
            date=datetime.fromisoformat(doc["modified"]).strftime("%m 月 %d 日")
            subtitle=f"{date}    ·    {len(doc['body'].strip())} 字"
            v.addWidget(label(subtitle,12,"#827D74"))
            self.docs.setItemWidget(item,host)
            if key==self.key:self.docs.setCurrentItem(item)
        if not rows:
            self.docs.addItem("    没有匹配的文稿")
            self.docs.item(0).setFlags(Qt.ItemFlag.NoItemFlags)

    def load_doc(self,key):
        self.key=key
        self.prefs["active"]=key
        row=self.library.get(key)
        with QSignalBlocker(self.title),QSignalBlocker(self.editor):
            self.title.setText(row["title"])
            self.editor.setPlainText(row["body"])
            tc=self.editor.textCursor()
            tc.select(tc.SelectionType.Document)
            fmt=tc.blockFormat()
            fmt.setLineHeight(142,1)
            tc.mergeBlockFormat(fmt)
            self.editor.document().clearUndoRedoStacks()
        self.apply_script(row["sentence"])
        self.saved.setText("已保存到本机")
        self.list_docs()
        self.persist()
        self.set_status(self.state.text())

    def choose(self,item):
        key=item.data(Qt.ItemDataRole.UserRole)
        if not key or key==self.key:return
        if self.running or self.waiting:self.stop()
        if self.save_doc():self.load_doc(key)
        else:self.list_docs()

    def save_doc(self):
        self.write_timer.stop()
        if self.edit_timer.isActive():self.apply_script()
        try:
            title=self.title.text()
            body=self.editor.toPlainText()
            old=self.library.get(self.key)
            self.library.save(self.key,title,body,self.prompt.index)
            self.saved.setText("已保存到本机")
            if old["title"]!=title or old["body"]!=body:self.list_docs()
            return True
        except (OSError,sqlite3.Error):
            self.saved.setText("保存失败，请导出")
            return False

    def new_doc(self,*args,title="",text=""):
        if self.running or self.waiting:self.stop()
        if not self.save_doc():return
        try:key=self.library.add(title,text)
        except sqlite3.Error as err:
            QMessageBox.warning(self,"无法新建",str(err))
            return
        self.search.clear()
        self.load_doc(key)
        self.editor.setFocus()

    def archive_doc(self):
        if self.running or self.waiting:self.stop()
        if not self.save_doc():return
        self.library.archive(self.key)
        self.search.clear()
        rows=self.library.listing()
        self.load_doc(rows[0]["id"] if rows else self.library.add())

    def show_archive(self):
        menu=QMenu(self)
        rows=self.library.listing(archived=True)
        menu.addAction("点击文稿即可恢复" if rows else "暂无归档文稿").setEnabled(False)
        for r in rows:
            a=menu.addAction(display_title(r["title"],r["body"])[:32].replace("&","&&"))
            a.setData(r["id"])
        a=menu.exec(self.archive_btn.mapToGlobal(self.archive_btn.rect().topLeft()))
        if a and a.data() and (self.running or self.waiting):self.stop()
        if a and a.data() and self.save_doc():
            self.library.archive(a.data(),False)
            self.search.clear()
            self.load_doc(a.data())
        menu.deleteLater()

    def from_cursor(self):
        if self.edit_timer.isActive():self.apply_script()
        cursor=self.editor.textCursor()
        cursor.movePosition(cursor.MoveOperation.Start,cursor.MoveMode.KeepAnchor)
        prefix=cursor.selectedText().replace("\u2029","\n")
        source=self.editor.toPlainText()
        start=0
        for i,sentence in enumerate(self.script):
            start=source.find(sentence,start)+len(sentence)
            if start>len(prefix):
                self.seek(i)
                break
        else:self.seek(len(self.script)-1)

    def edited(self):
        self.edit_timer.start()
        self.dirty()

    def dirty(self):
        self.saved.setText("保存中…")
        self.write_timer.start()

    def apply_script(self,index=None):
        self.edit_timer.stop()
        updated=split_script(self.editor.toPlainText())
        if index is None:
            index=self.prompt.index
            if self.script and updated and self.script[index] in updated:
                index=min((i for i,s in enumerate(updated) if s==self.script[index]),key=lambda i:abs(i-index))
            elif self.script and len(self.script)!=len(updated):index=0
        self.script=updated
        source=self.editor.toPlainText()
        self.sentence_ranges=[]
        pos=qt=0
        for sentence in updated:
            start=source.find(sentence,pos)
            if start<0:
                self.sentence_ranges=[]
                break
            qt+=len(source[pos:start].encode("utf-16-le"))//2
            end=qt+len(sentence.encode("utf-16-le"))//2
            self.sentence_ranges.append((qt,end))
            qt=end
            pos=start+len(sentence)
        self.location=(max(0,min(index,len(self.script)-1)),0)
        self.count.setText(f"  ·  {len(self.script)} 句")
        self.prompt.refresh()
        self.start_btn.setEnabled(bool(self.script))
        self.set_status(self.state.text())

    def export_text(self):
        filename,_=QFileDialog.getSaveFileName(self,"导出文稿","讲稿.txt","文本文件 (*.txt)")
        if filename:
            try:Path(filename).write_text(self.editor.toPlainText(),encoding="utf-8")
            except OSError as err:QMessageBox.warning(self,"无法导出",str(err))

    def import_text(self):
        filename,_=QFileDialog.getOpenFileName(self,"导入讲稿","","文本文件 (*.txt *.md);;所有文件 (*)")
        if filename:
            try:
                data=Path(filename).read_bytes()
                try:text=data.decode("utf-8-sig")
                except UnicodeDecodeError:text=data.decode("gb18030")
                if not split_script(text):raise ValueError("文件中没有可读的内容。")
                self.new_doc(title=Path(filename).stem,text=text)
            except (ValueError,OSError) as err:QMessageBox.warning(self,"无法导入",str(err))

    def locate_sentence(self):
        # Extra selections preserve both the user's caret and undo history.
        if not self.running or not self.prefs["linkEditor"] or self.prompt.index>=len(self.sentence_ranges):
            self.editor.setExtraSelections([])
            return
        a,b=self.sentence_ranges[self.prompt.index]
        sel=QTextEdit.ExtraSelection()
        tc=QTextCursor(self.editor.document())
        tc.setPosition(a)
        rect=self.editor.cursorRect(tc)
        tc.setPosition(b,QTextCursor.MoveMode.KeepAnchor)
        sel.cursor=tc
        color=QColor(self.prefs["marker"])
        color.setAlpha(95)
        sel.format.setBackground(color)
        self.editor.setExtraSelections([sel])
        height=self.editor.viewport().height()
        if rect.top()<0 or rect.bottom()>height:
            scroll=self.editor.verticalScrollBar()
            scroll.setValue(scroll.value()+rect.top()-height//4)

    def set_status(self,text):
        self.state.setText(text)
        self.prompt.update_state(text,self.running)
        busy=self.running or self.waiting
        self.editor.setReadOnly(busy)
        if not self.running:self.locate_sentence()
        self.release.setEnabled(self.audio.ready and not busy)
        self.progress_text.setText(f"第 {self.prompt.index+1} / {len(self.script)} 句" if self.script else "")
        for w in (self.device,self.lang):w.setEnabled(not busy)
        self.start_btn.setIcon(icon("pause" if busy else "play","#FFFFFF",17))
        self.start_btn.setText(" 暂停跟稿" if self.running else " 取消启动" if self.waiting else
                               " 继续跟稿" if self.location!=(0,0) else " 开始跟稿")

    def toggle(self):
        if self.running or self.waiting:self.stop()
        else:self.begin()

    def begin(self,preview=None):
        if self.edit_timer.isActive():self.apply_script()
        if not self.prompt.rows:return
        self.set_prompt_visible(True)
        if not self.audio.ready:
            self.waiting=True
            self.pending_preview=preview
            self.set_status("正在预热模型")
            self.audio.launch()
            return
        self.waiting=False
        self.running=True
        self.pending_preview=None
        self.persist()
        self.save_doc()
        self.set_status("正在连接")
        row=self.prompt.rows[self.prompt.index]
        self.audio.play(self.script,(row.line,row.start),self.lang.currentData(),self.device.currentData(),preview)

    def stop(self):
        self.waiting=self.running=False
        self.pending_preview=None
        self.audio.pause()
        self.save_doc()
        self.set_status("已暂停" if self.audio.ready else "正在预热模型")
        if not self.isVisible():self.open_panel()

    def event_message(self,event):
        kind=event["kind"]
        if kind=="cancelled":
            self.waiting=False
            self.pending_preview=None
            self.set_status("模型未启动")
            return
        if kind=="ready":
            if self.waiting:self.begin(self.pending_preview)
            else:self.set_status("本地模型就绪")
        elif kind=="started":
            self.set_status("正在聆听")
            self.locate_sentence()
        elif kind=="eof":self.stop()
        elif kind=="progress" and self.running:
            if event["advanced"]:
                line=event["line"]
                i=event["prompt"]
                changed=i!=self.prompt.index
                if changed:self.write_timer.start()
                self.location=(i,event["offset"] if line==i else 0)
                self.prompt.move_to(i,line,event["offset"])
                if changed:self.locate_sentence()
                if line==len(self.script)-1 and event["offset"]==self.prompt.rows[-1].end:
                    self.set_status("已到末句")
                else:self.set_status("跟稿中")
            elif event["status"]=="hold" and self.state.text()!="正在聆听":self.set_status("正在聆听")

    def step(self,delta):
        if 0<=self.prompt.index+delta<len(self.prompt.rows):self.seek(self.prompt.index+delta)

    def seek(self,index):
        if not self.prompt.rows:return
        index=min(max(index,0),len(self.prompt.rows)-1)
        if self.prompt.index==index and not self.location[1]:return
        row=self.prompt.rows[index]
        self.location=(row.line,row.start)
        self.prompt.move_to(index)
        self.write_timer.start()
        if self.running:self.begin(self.audio.preview)
        else:self.set_status(self.state.text())

    def failure(self,reason):
        self.waiting=self.running=False
        self.pending_preview=None
        self.set_status("启动失败" if not self.audio.ready else "已暂停")
        self.open_panel()
        self.error_dialog=QMessageBox(QMessageBox.Icon.Warning,"CueTrack",reason,parent=self)
        self.error_dialog.open()

    def open_panel(self):
        if not self.isVisible() and not self.manual:self.center()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def fold(self):
        self.persist()
        self.hide()
        self.set_prompt_visible(True)
        self.prompt.raise_()

    def keep_top(self):
        if os.name=="nt" and self.prompt.isVisible():
            ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(int(self.prompt.winId())),
                ctypes.c_void_p(-1),0,0,0,0,0x0013)

    def quit_app(self):
        if self.exiting:return
        if not self.save_doc() and QMessageBox.question(self,"文稿未保存","保存失败。仍要退出吗？",defaultButton=QMessageBox.StandardButton.No)==QMessageBox.StandardButton.No:return
        self.exiting=True
        self.library.close()
        self.persist()
        self.prompt.hide()
        self.hide()
        self.audio.shutdown()
        QApplication.quit()

    def closeEvent(self,event):
        if not self.exiting:self.quit_app()
        if self.exiting:event.accept()
        else:event.ignore()


def setup():
    app=QApplication(sys.argv)
    app.setApplicationName("CueTrack")
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setFont(font(14))
    app.setStyleSheet(STYLE)
    app.setWindowIcon(icon("brand",ACCENT,64))
    return app


def main(runtime=None):
    if os.name=="nt":ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CueTrack.Desktop")
    app=setup()
    if runtime:runtime.translate(app)
    name=("CueTrack.Windows." if runtime else "CueTrack.Desktop.Local.")+os.environ.get("USERNAME","local")
    other=QLocalSocket()
    other.connectToServer(name)
    if other.waitForConnected(300):
        other.disconnectFromServer()
        return 0
    server=QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    if not server.listen(name):return 1
    panel=Panel(runtime.prefs if runtime else PREFS)
    panel.audio.runtime=runtime
    def restore():
        conn=server.nextPendingConnection()
        if conn:conn.deleteLater()
        panel.open_panel()
    server.newConnection.connect(restore)
    panel.show()
    app.aboutToQuit.connect(panel.audio.shutdown)
    return app.exec()


if __name__=="__main__":
    sys.exit(main())
