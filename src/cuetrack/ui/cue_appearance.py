# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Live, persistent appearance controls for the prompt and manuscript editor."""
from PySide6.QtCore import Qt,QSignalBlocker
from PySide6.QtGui import QFont,QColor,QIcon
from PySide6.QtWidgets import (QApplication,QVBoxLayout,QHBoxLayout,QWidget,QPushButton,
    QSlider,QScrollArea,QTabWidget,QFontComboBox,QColorDialog,QCheckBox,QComboBox)
from cuetrack.ui.cue_art import font,label,button,icon,ACCENT,INK

COLORS=["#FFFFFF","#FFEAC6","#D5E8CF","#CEE2F4","#FBC5B7"]
PAINT=dict(color="#FFFFFF",readColor="#9D9C99",previewColor="#B7B5B2",backdrop="#181715",
           marker="#F4CC8C",markerInk="#292014",editorInk="#2E2C27",paper="#FFFEFC")
STYLE_DEFAULTS=dict(**PAINT,size=32,width=980,opacity=89,dx=0,dy=0,
                    family="Microsoft YaHei UI",bold=True,align="居中",leading=2,gap=6,
                    letter=0,shadow=True,highlight=True,dim=True,minimum=0,radius=15,
                    duration=360,monitor="",autoWidth=True,editorFont="Microsoft YaHei UI",
                    editorSize=18,linkEditor=True)
RANGES=dict(size=(16,84),width=(460,3200),opacity=(0,100),leading=(0,22),gap=(0,40),
            letter=(0,8),minimum=(0,700),radius=(0,32),duration=(0,800),editorSize=(13,36))
SHEET="""
QTabWidget::pane {border:none;background:transparent}
QTabBar::tab {background:transparent;padding:7px 10px;color:#716B62;border-bottom:2px solid #E9E6E1;font-size:13px}
QTabBar::tab:selected {color:#A03E24;border-bottom:2px solid #B64B2F}
QScrollArea {border:0;background:transparent}
QScrollArea > QWidget > QWidget {background:transparent}
QCheckBox {font-size:13px;spacing:7px}
QCheckBox::indicator {width:13px;height:13px;border:1px solid #948F86;border-radius:3px;background:white}
QCheckBox::indicator:checked {background:#AD4E34;border:3px solid #EBD4C9;width:9px;height:9px}
QComboBox::drop-down {width:14px}
"""


class Appearance:
    def build_styles(self,carrier,action,line,layout):
        self.drawer=QWidget()
        box=layout(QHBoxLayout,self.drawer)
        box.addWidget(line(True))
        right=layout(QVBoxLayout,margin=(16,0,14,8),spacing=8)
        box.addLayout(right)
        self.tabs=QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setStyleSheet(SHEET)
        right.addWidget(self.tabs,1)
        self.inputs={}
        self.sliders={}
        self.values={}
        self.paint_buttons={}
        self.drawer.setFixedWidth(290)
        def tab(name):
            scroll=QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            page=QWidget()
            scroll.setWidget(page)
            self.tabs.addTab(scroll,name)
            area=layout(QVBoxLayout,page,(1,12,12,8),9)
            area.setAlignment(Qt.AlignmentFlag.AlignTop)
            return area

        def slider(k,title):
            row=layout(QHBoxLayout)
            row.addWidget(label(title,13))
            row.addStretch()
            self.values[k]=label("",13,ACCENT,True)
            row.addWidget(self.values[k])
            area.addLayout(row)
            s=QSlider(Qt.Orientation.Horizontal)
            s.setRange(*RANGES[k])
            s.setValue(self.prefs[k])
            s.setFixedHeight(18)
            s.setAccessibleName(title)
            s.setCursor(Qt.CursorShape.PointingHandCursor)
            s.valueChanged.connect(lambda v:self.adjust(k,v))
            self.inputs[k]=self.sliders[k]=s
            area.addWidget(s)
            self.set_value(k)

        def check(k,title):
            b=QCheckBox(title)
            b.setChecked(self.prefs[k])
            self.inputs[k]=b
            b.toggled.connect(lambda v:self.adjust(k,v))
            area.addWidget(b)

        def family(k,title):
            area.addWidget(label(title,13))
            c=QFontComboBox()
            c.setMinimumWidth(0)
            c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            c.setMinimumContentsLength(6)
            c.setCurrentFont(QFont(self.prefs[k]))
            c.currentFontChanged.connect(lambda f:self.adjust(k,f.family()))
            self.inputs[k]=c
            area.addWidget(c)

        def color(k,title):
            row=layout(QHBoxLayout)
            row.addWidget(label(title,13))
            row.addStretch()
            b=QPushButton()
            b.setAccessibleName(title)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedSize(94,29)
            b.clicked.connect(lambda:self.custom_color(k))
            self.paint_buttons[k]=b
            row.addWidget(b)
            area.addLayout(row)

        area=tab("排版")
        family("family","提词字体")
        slider("size","字号")
        row=layout(QHBoxLayout)
        align=QComboBox()
        align.addItems(["左对齐","居中","右对齐"])
        align.setCurrentText(self.prefs["align"])
        self.inputs["align"]=align
        align.currentTextChanged.connect(lambda v:self.adjust("align",v))
        row.addWidget(align,1)
        strong=QCheckBox("加粗")
        strong.setChecked(self.prefs["bold"])
        strong.toggled.connect(lambda v:self.adjust("bold",v))
        self.inputs["bold"]=strong
        row.addSpacing(18)
        row.addWidget(strong)
        area.addLayout(row)
        slider("letter","字间距")
        slider("leading","行间距")
        slider("gap","两句间距")
        slider("duration","翻句时长")

        area=tab("配色")
        palette=layout(QHBoxLayout,spacing=7)
        self.swatches=[]
        for c,desc in zip(COLORS,["白色","暖黄","薄荷绿","浅蓝","珊瑚粉"]):
            b=button("check",desc,lambda checked=False,v=c:self.pick(v),30)
            self.swatches.append(b)
            palette.addWidget(b)
        palette.addStretch()
        area.addLayout(palette)
        color("color","当前句")
        color("previewColor","下一句")
        color("readColor","已读文字")
        color("marker","高亮底色")
        color("markerInk","高亮文字")
        color("backdrop","背景色")
        slider("opacity","背景不透明度")
        check("highlight","标出识别位置")
        check("dim","区分已读部分")
        check("shadow","文字投影")

        area=tab("窗口")
        area.addWidget(label("提词屏幕",13))
        monitor=QComboBox()
        monitor.addItem("跟随主屏幕","")
        for i,screen in enumerate(QApplication.screens(),1):
            g=screen.geometry()
            monitor.addItem(f"屏幕 {i}   ·   {g.width()} × {g.height()}",screen.name())
        monitor.setCurrentIndex(max(0,monitor.findData(self.prefs["monitor"])))
        monitor.currentIndexChanged.connect(lambda:self.adjust("monitor",monitor.currentData()))
        self.inputs["monitor"]=monitor
        area.addWidget(monitor)
        check("autoWidth","按屏幕自动调整宽度")
        slider("width","提词窗宽度")
        slider("minimum","最小内容高度")
        slider("radius","窗口圆角")
        restore=action("文稿库恢复自动布局",self.reset_panel,"quiet")
        restore.setFixedHeight(34)
        area.addWidget(restore)
        area.addWidget(label("拖动文字移位，拖动两侧调整宽度",12,"#77736B"))

        area=tab("文稿")
        family("editorFont","正文字体")
        slider("editorSize","正文字号")
        color("editorInk","正文文字")
        color("paper","稿纸颜色")
        check("linkEditor","跟稿时定位到当前句")
        area.addWidget(label("仅调整文稿编辑区",12,"#77736B"))

        right.addWidget(line())
        footer=layout(QHBoxLayout)
        footer.addWidget(action("顶部居中",self.recenter,glyph="pin"))
        footer.addStretch()
        footer.addWidget(action("恢复默认",self.reset_style))
        right.addLayout(footer)
        carrier.addWidget(self.drawer)
        self.drawer.hide()
        self.apply_editor_style()

    def set_value(self,k):
        value=self.prefs[k]
        self.values[k].setText("自动" if k=="minimum" and not value else
                               "关闭" if k=="duration" and not value else
                               str(value)+({"opacity":"%","duration":" ms"}.get(k," px")))

    def adjust(self,k,value):
        self.prefs[k]=value
        if k=="monitor":self.prefs.update(dx=0,dy=0)
        if k=="width":
            self.prefs["autoWidth"]=False
            with QSignalBlocker(self.inputs["autoWidth"]):self.inputs["autoWidth"].setChecked(False)
        if k in self.sliders:self.set_value(k)
        if k=="linkEditor":self.locate_sentence()
        elif k in ("editorFont","editorSize","editorInk","paper"):self.apply_editor_style()
        elif k in PAINT or k in ("opacity","highlight","shadow","dim","radius","duration"):self.prompt.update()
        else:self.prompt.refresh()
        self.save_timer.start()

    def apply_editor_style(self):
        f=font(self.prefs["editorSize"],False,self.prefs["editorFont"])
        f.setLetterSpacing(f.SpacingType.AbsoluteSpacing,.25)
        self.editor.setFont(f)
        self.editor.document().setDefaultFont(f)
        self.editor.setStyleSheet("QTextEdit {color:"+self.prefs["editorInk"]+";background:"+self.prefs["paper"]+";}")
        if hasattr(self,"script"):self.locate_sentence()

    def update_color(self):
        chosen=self.prefs["color"].upper()
        for b,c in zip(self.swatches,COLORS):
            b.setStyleSheet("QPushButton#flat {background:"+c+";border-radius:15px;border:2px solid "+("#6A645E" if c==chosen else "#DDD9D2")+"}")
            b.setIcon(icon("check",INK,17) if c==chosen else QIcon())
        for k,b in self.paint_buttons.items():
            c=self.prefs[k]
            rgb=QColor(c)
            text="#25221E" if rgb.red()*.3+rgb.green()*.59+rgb.blue()*.11>142 else "#FFFFFF"
            b.setText(c.upper())
            b.setStyleSheet("background:"+c+";color:"+text+";font-size:12px;border:1px solid #D4D0C9;")
        self.prompt.update()

    def pick(self,color,key="color"):
        self.adjust(key,color)
        self.update_color()
        self.persist()

    def custom_color(self,key):
        c=QColorDialog.getColor(QColor(self.prefs[key]),self,"选择颜色")
        if c.isValid():self.pick(c.name().upper(),key)

    def recenter(self):
        self.prefs.update(dx=0,dy=0)
        self.prompt.setGeometryForState()
        self.persist()

    def reset_style(self):
        self.prefs.update(STYLE_DEFAULTS)
        for k,w in self.inputs.items():
            v=self.prefs[k]
            with QSignalBlocker(w):
                if isinstance(w,QSlider):
                    w.setValue(v)
                    self.set_value(k)
                elif isinstance(w,QCheckBox):w.setChecked(v)
                elif isinstance(w,QFontComboBox):w.setCurrentFont(QFont(v))
                elif k=="monitor":w.setCurrentIndex(0)
                else:w.setCurrentText(v)
        self.update_color()
        self.apply_editor_style()
        self.prompt.refresh()
        self.persist()
