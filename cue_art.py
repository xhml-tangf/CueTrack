# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Small vector controls for the CueTrack desktop application."""
from functools import lru_cache
from PySide6.QtCore import Qt,QSize
from PySide6.QtGui import QPixmap,QIcon,QPainter,QFont
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QPushButton,QLabel

ACCENT="#B64B2F"
INK="#282621"
ICONS={
    "brand":'<rect x="1" y="1" width="22" height="22" rx="5.5" fill="#B64B2F" stroke="none"/><path fill="#fffdf5" stroke="none" d="M5 7h6v6.3l-3.4 4H5l2.6-4H5zm8 0h6v6.3l-3.4 4H13l2.6-4H13z"/>',
    "add":'<path d="M5 12h14M12 5v14"/>',
    "archive":'<path d="M4 9h16v11H4zM3 4h18v5H3zM10 13h4"/>',
    "search":'<circle cx="10" cy="10" r="6.5"/><path d="M15 15l6 6"/>',
    "export":'<path d="M4 14v6h16v-6M12 15V3m-5 5 5-5 5 5"/>',
    "close":'<path d="M6 6l12 12M6 18L18 6"/>',
    "min":'<path d="M5 12h14"/>',
    "prev":'<path d="M6 15l6-6 6 6"/>',
    "next":'<path d="M6 9l6 6 6-6"/>',
    "mic":'<rect x="9" y="2.5" width="6" height="12" rx="3"/><path d="M5.5 10v1a6.5 6.5 0 0 0 13 0v-1M12 18v3.5M9 21.5h6"/>',
    "play":'<path d="M8 5l11 7-11 7Z" fill="currentColor"/>',
    "pause":'<path d="M8 5.8v12.4M16 5.8v12.4" stroke-width="3.6"/>',
    "edit":'<path d="M12 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7M9 15l1-4L19 2l3 3-9 9-4 1z"/>',
    "sliders":'<path d="M3 7h4m5 0h9M3 17h9m5 0h4"/><circle cx="9.5" cy="7" r="2.6"/><circle cx="14.5" cy="17" r="2.6"/>',
    "folder":'<path d="M3 7V5a1 1 0 0 1 1-1h5l2.5 3H20a1 1 0 0 1 1 1v2H6L3 20V7ZM3 20h15a1.5 1.5 0 0 0 1.4-1l3-9"/>',
    "start":'<path d="M6 4h12M6 13l6-6 6 6M12 7v13"/>',
    "pin":'<path d="M7 4h10M9 4v7l-3 4h12l-3-4V4M12 15v6"/>',
    "pop":'<path d="M10 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5M14 3h7v7M21 3l-10 10"/>',
    "check":'<path d="M5 12l4.5 4.5L19 7" stroke-width="2.5"/>',
    "palette":'<path d="M12 3a9 9 0 1 0 0 18c3 0 0-4 3-5 3-.6 6-.3 6-5 0-4-4-8-9-8Z"/><circle cx="8" cy="9" r=".8"/><circle cx="13" cy="7" r=".8"/><circle cx="17" cy="10" r=".8"/><circle cx="7" cy="14" r=".8"/>',
    "restore":'<path d="M4 11a8 8 0 1 1 2.5 7M4 5v6h6"/>',
    "down":'<path d="M6 9l6 6 6-6"/>',
}

def font(px,bold=False,name="Microsoft YaHei UI"):
    f=QFont(name)
    f.setPixelSize(px)
    f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    return f

@lru_cache(maxsize=256)
def pix(key,size,color="#C8CED6",dpr=2):
    xml=('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="'+color+
         '" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8">'+ICONS[key].replace("currentColor",color)+'</svg>')
    pm=QPixmap(size*dpr,size*dpr)
    pm.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pm)
    QSvgRenderer(xml.encode()).render(painter)
    painter.end()
    pm.setDevicePixelRatio(dpr)
    return pm

def icon(key,color="#CFD5DE",size=18):
    return QIcon(pix(key,size,color))

def button(key,tip,callback,side=32,ink="#CFD5DE",size=18):
    b=QPushButton()
    b.setIcon(icon(key,ink,size))
    b.setIconSize(QSize(size,size))
    b.setFixedSize(side,side)
    b.setToolTip(tip)
    b.setAccessibleName(tip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    b.setObjectName("flat")
    b.clicked.connect(callback)
    return b

def label(text,px=14,color="#25231F",bold=False):
    w=QLabel(text)
    w.setFont(font(px,bold))
    w.setStyleSheet("color:"+color+"; background:transparent")
    return w
