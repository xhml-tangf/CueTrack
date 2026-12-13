# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Sample whole-device NVIDIA memory with the real Windows bridge and test audio."""
import csv
import statistics
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from PySide6.QtCore import QTimer,Qt
from cuetrack.app.cuetrack_ui import setup, Panel, ROOT
from benchmarks.paired_cases import scenario


def main():
    app=setup()
    temp=tempfile.TemporaryDirectory(dir=ROOT/"results")
    win=Panel(Path(temp.name)/"settings.json",preheat=False)
    for w in (win.prompt,win):
        w.hide()
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.show()
    script,_,audio=scenario("switch")
    win.editor.setPlainText("\n".join(script))
    win.apply_script()
    stage="before"
    samples=[]
    route=[]
    errors=[]
    start=time.monotonic()
    done=threading.Event()
    def sample():
        while not done.is_set():
            try:
                line=subprocess.check_output(["nvidia-smi","-i","0","--query-gpu=memory.used,memory.total",
                         "--format=csv,noheader,nounits"],text=True,timeout=8)
                values=list(map(int,line.strip().split(",")))
                if len(values)==2:samples.append((round(time.monotonic()-start,3),stage,*values))
            except (ValueError,subprocess.SubprocessError):pass
            done.wait(.4)
    worker=threading.Thread(target=sample,daemon=True)
    worker.start()
    def change(label):
        nonlocal stage
        stage=label
        print(label,round(time.monotonic()-start,2),flush=True)
    def launch():
        change("loading")
        win.audio.launch()
    def ready(e):
        kind=e["kind"]
        if kind=="ready":
            change("idle")
            QTimer.singleShot(4000,lambda:win.begin(audio))
        if kind=="started":
            if not win.isVisible() or not win.prompt.isVisible():return fail("not dual window")
            change("playing")
        if kind=="progress" and e["advanced"] and (not route or route[-1]!=e["line"]):
            route.append(e["line"])
            if not win.editor.extraSelections():return fail("missing sentence highlight")
        if kind=="eof":
            if not win.isVisible() or not win.prompt.isVisible():return fail("panel did not return")
            change("paused")
            QTimer.singleShot(4000,finish)
    def finish():
        change("unloading")
        win.release.click()
        if win.audio.ready or not win.isVisible():return fail("release failed")
        change("released")
        QTimer.singleShot(4000,win.quit_app)
    def fail(msg):
        errors.append(msg)
        win.quit_app()
    win.audio.message.connect(ready)
    win.audio.error.connect(fail)
    QTimer.singleShot(6000,launch)
    QTimer.singleShot(180000,lambda:fail("timeout"))
    try:
        app.exec()
    finally:
        done.set()
        worker.join(timeout=3)
    with (ROOT/"results"/"gpu_ui.csv").open("w",newline="") as f:
        out=csv.writer(f)
        out.writerow(["seconds","stage","used_MiB","total_MiB"])
        out.writerows(samples)
    print("route",route)
    assert not errors,errors
    assert route==[0,1,2,3,7,8,4,5]
    for label in ("before","loading","idle","playing","paused","released"):
        mem=[row[2] for row in samples if row[1]==label]
        print(label,len(mem),"min/median/max MiB",min(mem),statistics.median(mem),max(mem))
    print("total MiB",samples[0][3])

if __name__=="__main__":
    main()
