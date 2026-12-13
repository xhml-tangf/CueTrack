# SPDX-License-Identifier: AGPL-3.0-only
"""Entry point for the self-contained Windows ZIP."""
from pathlib import Path
import os
import sys
import ctypes
from PySide6.QtCore import QTranslator
from PySide6.QtWidgets import QMessageBox
from cuetrack.storage.model_store import DATA

ROOT = Path(__file__).resolve().parent.parent
PYTHON = str(ROOT / "python.exe")


class Runtime:
    engine = ROOT / "engine"
    prefs = DATA / "window.json"

    def translate(self, app):
        self.translation = QTranslator(app)
        if self.translation.load(str(ROOT / "PySide6/translations/qtbase_zh_CN.qm")):
            app.installTranslator(self.translation)

    def command(self):
        return [PYTHON, "-B", "-X", "utf8", "-u", "-m", "cuetrack.asr.native"]

    def prepare(self, parent):
        accepted = DATA / "accepted-r2-86ff0251"
        if not accepted.exists():
            box = QMessageBox(parent)
            box.setWindowTitle("CueTrack · 首次使用")
            box.setText("下载离线语音模型")
            box.setInformativeText(
                "CueTrack 使用网易有道 Confucius4-R2T2 Q8。首次从 Hugging Face 下载约 2.18 GB，"
                "请预留 5 GB 磁盘空间。下载完成后可离线跟稿。\n\n"
                "点击「显示详细信息」可阅读《网易有道模型使用许可协议》。"
                "确认适用并同意后即可下载。")
            box.setDetailedText((ROOT.parent / "licenses/MODEL_LICENSE_zh").read_text(encoding="utf8"))
            yes = box.addButton("同意并下载", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("稍后", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() != yes:
                return False
            accepted.touch()
        return True


if __name__ == "__main__":
    try:
        os.environ.pop("SD_ENABLE_ASIO", None)
        from cuetrack.app.cuetrack_ui import main
        sys.exit(main(Runtime()))
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(None, str(exc), "CueTrack", 16)
        sys.exit(1)
