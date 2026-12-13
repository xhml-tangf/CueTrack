# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Interactive Windows smoke test. Plays only the prepared local fixture into the UI."""
import ctypes
import sys
import tempfile
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from cuetrack.app.cuetrack_ui import setup, Panel, ROOT, COLORS, load_prefs
from benchmarks.paired_cases import scenario
from cuetrack.ui.overlay_rows import word_spans

def main():
    app=setup()
    path=ROOT/"results"/"ui-check"
    path.mkdir(parents=True,exist_ok=True)
    temp=tempfile.TemporaryDirectory(dir=path)
    quick="--quick" in sys.argv
    settings=path/temp.name/"settings.json"
    win=Panel(settings,preheat=not quick)
    win.show()
    app.processEvents()
    bar=win.prompt
    win.reset_style()
    win.keep_top()
    print("top geometry",bar.geometry(),"dpi",bar.devicePixelRatio(),flush=True)
    assert bar.y()==0 and abs(bar.geometry().center().x()-app.primaryScreen().geometry().center().x())<=1
    assert ctypes.windll.user32.GetWindowLongW(ctypes.c_void_p(int(bar.winId())),-20)&8
    assert bar.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    # Do not leave a test window intercepting clicks while the model loads.
    for w in (bar,win):
        w.hide()
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.show()
    app.processEvents()
    def capture(w,file):
        pm=w.grab()
        pm.scaledToWidth(w.width(),Qt.TransformationMode.SmoothTransformation).save(str(path/file))
    capture(win,"panel.png")
    win.style_toggle.click()
    app.processEvents()
    capture(win,"drawer.png")
    for n in range(1,4):
        win.tabs.setCurrentIndex(n)
        app.processEvents()
        capture(win,f"styles{n}.png")
    win.tabs.setCurrentIndex(0)
    win.resize(840,530)
    app.processEvents()
    capture(win,"compact.png")
    win.move(40,235)
    win.persist()
    state=load_prefs(settings)
    assert state["manual"] and state["panelW"]==840 and state["panelH"]==530
    win.reset_panel()
    app.processEvents()
    win.style_toggle.click()
    app.processEvents()
    capture(bar,"prompt.png")
    win.location=(0,9)
    bar.set_word(9)
    capture(bar,"position.png")
    assert bar.mark==word_spans(win.script[0])[8]
    bar.move_to(1,1,4)
    assert bar.source and bar.mark==word_spans(win.script[1])[3]
    bar.motion.pause()
    heights=[]
    for ms in (0,90,180,270,360):
        bar.motion.setCurrentTime(ms)
        heights.append(bar.phase)
        capture(bar,"turn"+str(ms)+".png")
    assert heights==sorted(heights) and heights[0]==0 and heights[-1]==1
    bar.finish_motion()
    bar.move_to(0)
    assert bar.mark is None and bar.source
    bar.finish_motion()
    win.location=(0,0)
    win.sliders["size"].setValue(42)
    win.sliders["opacity"].setValue(48)
    win.sliders["width"].setValue(560)
    QTest.mouseClick(win.swatches[1],Qt.MouseButton.LeftButton)
    win.persist()
    cfg=load_prefs(win.path)
    assert (cfg["size"],cfg["width"],cfg["opacity"],cfg["color"])==(42,560,48,COLORS[1])
    assert not cfg.get("draft")
    QTest.mouseClick(bar.next,Qt.MouseButton.LeftButton)
    assert bar.index==1
    QTest.mouseClick(bar.prev,Qt.MouseButton.LeftButton)
    assert bar.index==0
    capture(bar,"style.png")
    win.inputs["align"].setCurrentText("左对齐")
    win.inputs["bold"].setChecked(False)
    for key,val in (("gap",16),("letter",1),("leading",6),("minimum",285),("duration",0),("editorSize",22)):
        win.sliders[key].setValue(val)
    win.pick("#333C31","backdrop")
    win.pick("#A7D5CB","previewColor")
    win.pick("#FCF5EA","paper")
    win.seek(1)
    assert bar.source is None and bar.text_h>=285
    win.set_prompt_visible(False)
    assert win.isVisible() and not bar.isVisible()
    win.set_prompt_visible(True)
    assert win.isVisible() and bar.isVisible()
    win.seek(0)
    capture(bar,"personalized.png")
    win.reset_style()
    first=win.key
    win.new_doc(title="季度会议",text="今天谈到的第一个问题，就是在每次开会的时候，我们应该怎样才能让所有人都有机会表达自己的意见？\nWe need to understand why people sometimes hesitate to speak up in a meeting, and what can make the next conversation more productive.\n欢迎大家！")
    assert len(bar.rows)==3
    assert len(bar.blocks)==2 and all(block.lineCount()>1 for block,_,_ in bar.blocks)
    for i,(block,_,_) in enumerate(bar.blocks):
        assert block.text()==win.script[i]
        assert sum(block.lineAt(j).textLength() for j in range(block.lineCount()))==len(win.script[i])
    app.processEvents()
    capture(bar,"long.png")
    win.seek(1)
    bar.motion.setCurrentTime(180)
    capture(bar,"turn_long.png")
    QTest.qWait(250)
    assert not bar.source and bar.text_h==bar.target.height
    second=win.key
    win.title.setText("季度大会")
    win.search.setText("季度")
    assert win.docs.count()==1
    win.search.clear()
    win.choose(win.docs.item(1))
    assert win.key==first and win.library.get(second)["sentence"]==1
    win.choose(win.docs.item(0))
    assert win.key==second and win.title.text()=="季度大会" and bar.index==1
    win.archive_doc()
    assert len(win.library.listing(True))==1 and win.key==first
    win.library.archive(second,False)
    win.list_docs()
    win.fold()
    app.processEvents()
    assert not win.isVisible() and bar.isVisible()
    QTest.mouseDClick(bar,Qt.MouseButton.LeftButton)
    assert win.isVisible()
    win.recenter()
    if quick:
        # Both windows reflect the same measured stage. Cancelling auto-start
        # leaves the warmup running, while stopping preparation cancels both.
        from unittest.mock import patch
        with patch.object(win.audio,"launch"):
            win.event_message(dict(kind="loading",stage="warmup",done=5,total=8))
            assert win.activity.isVisible() and "62%" in bar.status.text()
            assert not win.editor.isReadOnly() and win.activity.clock.isActive()
            win.start_btn.click()
            assert win.waiting and not win.running and win.editor.isReadOnly()
            assert "取消" in win.start_btn.text() and win.audio.stream is None
            bar.play.click()
            assert not win.waiting and win.activity.isVisible() and not win.editor.isReadOnly()
            win.start_btn.click()
            win.activity.cancel.click()
            assert not win.waiting and not win.activity.isVisible() and not win.activity.clock.isActive()
            win.event_message(dict(kind="loading",stage="download",done=200000000,total=1000000000))
            assert "20%" in bar.status.text() and "GB" in win.activity.elapsed.text()
            win.activity.cancel.click()
            assert "继续下载" in win.release.text()
        key=win.key
        win.archive_doc()
        assert win.undo_btn.isVisible()
        win.undo_btn.click()
        assert win.key==key and not win.library.get(key)["archived"]
        win.notice.hide()
        print("loading, cancellation, progress and archive undo passed")
        # Test rapid updates and a style reflow without starting an audio device.
        win.running=True
        def progress(line,offset):
            win.event_message(dict(kind="progress",advanced=True,line=line,prompt=line,offset=offset))
            assert bar.mark==word_spans(win.script[line])[offset-1]
        progress(0,6)
        win.sliders["size"].setValue(36)
        assert bar.mark==word_spans(win.script[0])[5]
        progress(1,2)
        selected=win.editor.extraSelections()
        assert selected[0].cursor.selectedText()==win.script[1]
        win.inputs["linkEditor"].setChecked(False)
        assert not win.editor.extraSelections()
        win.inputs["linkEditor"].setChecked(True)
        win.set_status("跟稿中")
        capture(win,"tracking-panel.png")
        bar.motion.setCurrentTime(110)
        progress(1,3)
        assert bar.source and bar.phase>0
        progress(2,2)
        progress(5,3)
        win.event_message(dict(kind="progress",advanced=False,status="hold"))
        assert bar.mark==word_spans(win.script[5])[2]
        win.fold()
        win.stop()
        assert win.isVisible() and bar.isVisible() and not win.editor.extraSelections()
        win.seek(5)
        assert bar.mark is None
        win.seek(0)
        QTest.qWait(220)
        assert bar.index==0 and not bar.source and bar.y()==0
        # Replay the real Q8 recognition stream into the desktop position UI.
        terms=ROOT/"results"/"paired"/"quant_q8"/"spoken.json"
        if terms.exists():
            import json
            from cuetrack.alignment.spoken_tracker import SpokenTracker
            cases=json.loads(terms.read_text(encoding="utf8"))
            for sample in cases:
                win.editor.setPlainText(sample["script"]+"。\n下一句继续。")
                win.apply_script(0)
                assert bar.index==0
                model=SpokenTracker(win.script)
                win.running=True
                for step,tail in enumerate(sample["tails"]):
                    pos=model.feed(tail,.32*(step+1))
                    win.event_message(dict(kind="progress",line=pos.line,prompt=pos.prompt_line,
                                            offset=pos.offset,status=pos.status,advanced=pos.advanced))
                assert bar.index==1,(sample["script"],bar.index)
                win.stop()
            print("Q8 terms through UI",len(cases))
        win.quit_app()
        print("library and layout passed")
        return 0
    script,events,signal=scenario("switch")
    win.editor.setPlainText("\n".join(script))
    win.apply_script()
    assert len(win.script)==len(script)
    assert [x.strip() for x in script]==win.script
    print("fixture",len(win.script),len(bar.rows),bar.index,flush=True)
    route=[]
    passed=[]
    counts={"motion":0,"marked":0,"reentry":0}
    def finished():counts["motion"]+=1
    bar.motion.finished.connect(finished)
    def abort(msg):
        print("FAILED",msg,flush=True)
        win.audio.shutdown()
        app.exit(3)
    def callback(event):
        k=event["kind"]
        if k=="started":
            print("started",win.running,win.isVisible(),"sample",win.audio.preview is signal,flush=True)
            if not win.isVisible() or not bar.isVisible() or not win.running:abort("dual window missing")
        if k=="progress" and event["advanced"]:
            if bar.index!=event["prompt"]:return abort("prompt mismatch")
            expected=word_spans(win.script[event["line"]])[event["offset"]-1] if event["line"]==bar.index else None
            if bar.mark!=expected:return abort("position mismatch")
            if bar.mark:counts["marked"]+=1
            if bar.source and abs(bar.step)>1:counts["reentry"]+=1
            if not route or route[-1]!=event["line"]:
                route.append(event["line"])
                print("line",event["line"],"at",event["audio"],"row",bar.index,"offset",event["offset"],flush=True)
            if len(route)==5:capture(bar,"live.png")
        if k=="eof":
            print("route",route,counts,flush=True)
            if not win.isVisible() or not bar.isVisible():return abort("panel unavailable after stop")
            if min(counts.values())<1 or bar.source:return abort("motion coverage incomplete")
            if route!=[0,1,2,3,7,8,4,5] or win.running:abort("unexpected route or stop state")
            else:
                passed.append(True)
                QTimer.singleShot(100,win.quit_app)
    win.audio.message.connect(callback)
    win.audio.error.connect(abort)
    QTimer.singleShot(165000,lambda:abort("timeout"))
    win.begin(signal)
    code=app.exec()
    return code or (0 if passed else 4)

if __name__=="__main__":
    sys.exit(main())
