# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Shared live feedback for the two desktop windows."""
import math
from time import monotonic
from PySide6.QtCore import Qt, QRectF, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QSizePolicy, QPushButton
from cuetrack.ui.cue_art import ACCENT, label

# Unmeasured steps use activity animation. Only worker reports advance a measured bar.
STAGES = {
    "start": "启动本地引擎",
    "engine": "初始化识别引擎",
    "download": "下载语音模型",
    "verify": "校验模型文件",
    "weights": "加载语音模型",
    "encoder": "加载音频编码器",
    "warmup": "预热语音模型",
    "dictionary": "载入发音词典",
    "aligning": "准备当前文稿",
    "connecting": "连接麦克风",
}


def draw_track(p, rect, fraction, phase, dark=False):
    p.fillRect(rect, QColor("#504A41" if dark else "#EBDED5"))
    color = QColor("#F4CC8C" if dark else ACCENT)
    if fraction is None:
        width = .23 * rect.width()
        x = rect.x() + (rect.width()-width) * (.5 - .5*math.cos(phase*3.7))
    else:
        width = min(1, max(0, fraction)) * rect.width()
        x = rect.x()
    p.fillRect(QRectF(x, rect.y(), width, rect.height()), color)


class SignalMark(QWidget):
    """Microphone indicator. Only actual signal amplitudes move the live meter."""
    def __init__(self):
        super().__init__()
        self.setFixedSize(22, 20)
        self.mode = "idle"
        self.samples = [0.] * 5

    def level(self, value):
        self.samples = self.samples[1:] + [value]
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if self.mode == "live":
            p.setBrush(QColor("#28694F"))
            for i, value in enumerate(self.samples):
                h = 3 + 15 * math.sqrt(value)
                p.drawRoundedRect(QRectF(2+i*4, 10-h/2, 2.6, h), 1.3, 1.3)
        else:
            c = QColor({"ready":"#36745C", "loading":ACCENT, "error":"#B33822"}.get(self.mode,"#998F82"))
            p.setBrush(c)
            p.drawEllipse(QRectF(7,6,8,8))
            c.setAlpha(31)
            p.setBrush(c)
            p.drawEllipse(QRectF(4,3,14,14))
        p.end()


class Activity(QWidget):
    """Inline progress, no blocking dialogs while loading or verifying the model."""
    tick = Signal()
    def __init__(self):
        super().__init__()
        self.setFixedHeight(68)
        self.stage = ""
        self.fraction = None
        self.measure = ""
        self.started = 0.
        self.queued = False
        self.clock = QTimer(self, interval=50)
        self.clock.timeout.connect(self.refresh)
        self.reveal = QTimer(self, interval=280, singleShot=True)
        self.reveal.timeout.connect(self.show)
        row = QHBoxLayout(self)
        row.setContentsMargins(25, 8, 24, 9)
        row.setSpacing(12)
        body = QVBoxLayout()
        body.setSpacing(3)
        head = QHBoxLayout()
        head.setSpacing(9)
        self.title = label("", 14, "#332F29", True)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        head.addWidget(self.title, 1)
        self.elapsed = label("", 12, "#76665B")
        head.addWidget(self.elapsed)
        body.addLayout(head)
        self.hint = label("", 12, "#746B60")
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        self.hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        body.addWidget(self.hint)
        row.addLayout(body, 1)
        self.cancel = QPushButton("停止加载")
        self.cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel.setObjectName("quiet")
        self.cancel.setFixedHeight(30)
        row.addWidget(self.cancel)
        self.hide()

    def show_step(self, stage, done=0, total=0):
        if not self.stage:
            self.started = monotonic()
            self.clock.start()
            # Keep the editor still on warm starts and manual seeks.
            if stage in ("aligning", "connecting"):
                self.reveal.start()
            else:
                self.show()
        self.stage = stage
        self.title.setText(STAGES[stage])
        self.fraction = done / total if total else None
        self.measure = ""
        if total:
            if stage == "download":
                self.measure = f"{done/1e9:.2f} / {total/1e9:.2f} GB"
            else:
                self.measure = f"{int(self.fraction*100)}%"
        self.cancel.setText("暂停下载" if stage == "download" else "停止加载")
        self.cancel.setVisible(stage not in ("aligning","connecting"))
        self.refresh()

    def refresh(self):
        if not self.stage:
            return
        elapsed = int(monotonic()-self.started)
        stamp = f"{elapsed//60:02d}:{elapsed%60:02d}"
        self.elapsed.setText((self.measure+"   ·   " if self.measure else "") + stamp)
        if self.stage in ("aligning","connecting"):
            hint = "看到「正在聆听」即可开始朗读"
        elif self.queued:
            hint = "就绪后自动开始跟稿，麦克风尚未开启"
        elif self.stage=="download":
            hint = "可以继续编辑文稿，下载中断后可续传"
        elif elapsed>=45:
            hint = "准备时间较长，可先编辑文稿或停止加载后重试"
        else:
            hint = "可继续编辑文稿，或点击「就绪后跟稿」"
        self.hint.setText(hint)
        self.update()
        self.tick.emit()

    def finish(self):
        self.reveal.stop()
        self.clock.stop()
        self.stage = ""
        self.fraction = None
        self.queued = False
        self.hide()
        self.tick.emit()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#FBF5EF"))
        draw_track(p, QRectF(0, self.height()-3, self.width(), 3), self.fraction, monotonic())
        p.end()
