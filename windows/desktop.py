# SPDX-License-Identifier: AGPL-3.0-only
"""Entry point for the self-contained Windows ZIP."""
from pathlib import Path
import json
import os
import sys
import ctypes
from PySide6.QtCore import QProcess, Qt, QTimer, QTranslator
from PySide6.QtWidgets import QMessageBox, QProgressDialog
from model_store import DATA, TOTAL

ROOT = Path(__file__).resolve().parent.parent
PYTHON = str(ROOT / "python.exe")


class Runtime:
    engine = ROOT / "engine"
    prefs = DATA / "window.json"
    checked = False

    def translate(self, app):
        self.translation = QTranslator(app)
        if self.translation.load(str(ROOT / "PySide6/translations/qtbase_zh_CN.qm")):
            app.installTranslator(self.translation)

    def command(self):
        return [PYTHON, "-B", "-X", "utf8", "-u", str(ROOT / "app/native.py")]

    def prepare(self, parent):
        if self.checked:
            return True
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
        while True:
            dlg = QProgressDialog("正在检查本地模型…", "取消", 0, 1000, parent)
            dlg.setWindowTitle("CueTrack · 语音模型")
            dlg.setWindowModality(Qt.WindowModality.ApplicationModal)
            dlg.setMinimumWidth(425)
            dlg.setMinimumDuration(0)
            dlg.setAutoClose(False)
            dlg.setAutoReset(False)
            dlg.setValue(0)
            task = QProcess(dlg)
            def update():
                while task.canReadLine():
                    stage, done = json.loads(bytes(task.readLine()))
                    dlg.setLabelText(f"{stage}    {done/1e9:.2f} / {TOTAL/1e9:.2f} GB")
                    dlg.setValue(done * 1000 // TOTAL)
            task.readyReadStandardOutput.connect(update)
            task.finished.connect(lambda code, status: dlg.done(1))
            task.errorOccurred.connect(lambda _: dlg.done(1))
            QTimer.singleShot(0, lambda: task.start(PYTHON, ["-B", "-X", "utf8", "-u", str(ROOT / "app/model_store.py")]))
            result = dlg.exec()
            if task.state() != QProcess.ProcessState.NotRunning:
                task.kill()
                task.waitForFinished(3000)
            reason = bytes(task.readAllStandardError()).decode("utf8", "replace").strip()
            ok = (task.error() != QProcess.ProcessError.FailedToStart and
                  task.exitStatus() == QProcess.ExitStatus.NormalExit and task.exitCode() == 0)
            dlg.deleteLater()
            if not result:
                return False
            if ok:
                self.checked = True
                return True
            if QMessageBox.warning(parent, "模型准备失败", (reason or "请完整解压下载的文件。") +
                                   "\n已下载的完整分块会保留。", QMessageBox.Retry | QMessageBox.Cancel) != QMessageBox.Retry:
                return False


if __name__ == "__main__":
    try:
        os.environ.pop("SD_ENABLE_ASIO", None)
        from cuetrack_ui import main
        sys.exit(main(Runtime()))
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(None, str(exc), "CueTrack", 16)
        sys.exit(1)
