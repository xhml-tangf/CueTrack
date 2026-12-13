# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Local Qt bridge. Keep audio and user documents off disk."""
import base64
import json
import os
from pathlib import Path
import queue
import time

import numpy as np
from PySide6.QtCore import QObject, QProcess, QTimer, Signal

ROOT=Path(__file__).resolve().parent
RATE=16000


def microphones():
    import sounddevice as sd
    for index,d in enumerate(sd.query_devices()):
        if d["max_input_channels"] < 1:continue
        if os.name=="nt" and sd.query_hostapis(d["hostapi"])["name"]!="MME":continue
        if "映射器" in d["name"] or "Sound Mapper" in d["name"]:continue
        yield index,d["name"]


class LocalAudio(QObject):
    message=Signal(dict)
    level=Signal(float)
    error=Signal(str)

    def __init__(self,parent=None):
        super().__init__(parent)
        self.proc=None
        self.runtime=None
        self.retiring=set()
        self.ready=False
        self.playing=False
        self.gen=0
        self.stream=None
        self.timer=QTimer(self,interval=16)
        self.timer.timeout.connect(self.pump)
        self.timeout=QTimer(self,interval=120000,singleShot=True)
        self.timeout.timeout.connect(self.timed_out)
        self.stage=""
        self.preview=None
        self.err=""
        self.buf=b""

    def launch(self):
        if self.proc:return
        try:
            if self.runtime and not self.runtime.prepare(self.parent()):
                self.message.emit(dict(kind="cancelled"))
                return
        except OSError as exc:
            self.error.emit("无法准备模型文件。"+str(exc))
            return
        self.err=""
        self.buf=b""
        p=self.proc=QProcess(self)
        p.setWorkingDirectory(str(ROOT))
        p.readyReadStandardOutput.connect(self.receive)
        p.readyReadStandardError.connect(self.read_err)
        p.finished.connect(self.exited)
        p.errorOccurred.connect(self.process_error)
        if self.runtime:
            p.setWorkingDirectory(str(self.runtime.engine))
            cmd=self.runtime.command()
        else:
            cmd=["bash","-lc","source stream_env.sh r2 && exec python -u overlay_engine.py"]
            if os.name=="nt":cmd.insert(0,"wsl.exe")
        self.loading(dict(kind="loading",stage="start"))
        p.start(cmd[0],cmd[1:])

    def loading(self,event):
        self.stage=event["stage"]
        self.timeout.start(360000 if self.stage=="download" else 120000)
        self.message.emit(event)

    def timed_out(self):
        self.failed("模型下载超时。请检查网络后重试，已下载的完整分块会保留。" if self.stage=="download"
                    else "模型启动超时，请检查显卡驱动和可用内存。")

    def process_error(self,status):
        if status==QProcess.ProcessError.FailedToStart and self.sender() is self.proc:
            self.failed("无法启动本地引擎，请重新完整解压程序。" if self.runtime else "无法启动 WSL，请检查本机的 WSL 安装。")

    def read_err(self):
        if self.sender() is self.proc:
            self.err=(self.err+bytes(self.proc.readAllStandardError()).decode("utf8","replace"))[-360:]

    def exited(self,*args):
        if self.sender() is self.proc:
            self.failed("本地跟稿引擎已退出。"+self.err.strip())

    def receive(self):
        if self.sender() is not self.proc:return
        self.buf+=bytes(self.proc.readAllStandardOutput())
        while self.proc is not None and b"\n" in self.buf:
            line,self.buf=self.buf.split(b"\n",1)
            try:event=json.loads(line)
            except ValueError:continue
            k=event.get("kind")
            if k=="error":
                self.failed("引擎错误："+event["detail"])
                return
            if k=="loading":
                self.loading(event)
            elif k=="ready":
                self.timeout.stop()
                self.ready=True
                self.message.emit(event)
            elif self.playing and event.get("gen")==self.gen:
                if k=="started":
                    self.message.emit(dict(kind="connecting"))
                    QTimer.singleShot(25,self,lambda e=event:self.connected(e))
                    continue
                elif k=="progress":
                    self.acked=event["audio"]
                self.message.emit(event)

    def connected(self,event):
        if not self.playing or self.gen!=event["gen"]:return
        try:self.open_input()
        except Exception as exc:
            self.pause()
            self.error.emit("无法打开麦克风，请更换输入设备。\n"+str(exc))
            return
        self.message.emit(event)

    def send(self,cmd,**kwargs):
        if self.proc:
            self.proc.write((json.dumps(dict(cmd=cmd,**kwargs))+"\n").encode())

    def play(self,script,start,lang,device,preview=None):
        if not self.ready:raise RuntimeError("模型还未准备好")
        self.pause()
        self.device=device
        self.preview=preview
        self.playing=True
        self.gen+=1
        self.send("start",gen=self.gen,script=script,start=start,lang=lang)

    def open_input(self):
        self.sent=self.acked=0.
        self.started=time.perf_counter()
        self.index=0
        if self.preview is None:
            import sounddevice as sd
            q=self.packets=queue.Queue(24)
            self.overflow=False
            def audio(indata,frames,clock,status):
                if status.input_overflow:self.overflow=True
                try:q.put_nowait(indata[:,0].copy())
                except queue.Full:self.overflow=True
            self.stream=sd.InputStream(device=self.device,channels=1,dtype="float32",samplerate=RATE,
                                       blocksize=1280,callback=audio)
            self.stream.start()
        self.timer.start()

    def pump(self):
        if not self.playing:return
        if self.preview is None and (self.overflow or not self.stream.active):
            self.pause()
            self.error.emit("麦克风输入中断，请重新开始或更换设备。")
            return
        if self.sent-self.acked>3.0:
            self.pause()
            self.error.emit("跟稿积压超过 3 秒，已暂停以免误跳。请继续跟稿。")
            return
        if self.preview is not None:
            t=time.perf_counter()-self.started
            if self.index>=len(self.preview):
                if t>self.sent+1.2:self.message.emit(dict(kind="eof"))
                return
            if t<(self.index+1280)/RATE:return
            x=self.preview[self.index:self.index+1280]
            self.index+=len(x)
        else:
            try:x=self.packets.get_nowait()
            except queue.Empty:return
        self.sent+=len(x)/RATE
        self.level.emit(min(1.,float(np.sqrt(np.mean(x*x)))*10))
        self.proc.write(b"@"+base64.b64encode(x.astype("<f4",copy=False).tobytes())+b"\n")

    def pause(self):
        self.timer.stop()
        if self.playing:self.send("pause")
        self.playing=False
        if self.stream is not None:
            stream,self.stream=self.stream,None
            stream.abort(ignore_errors=True)
            stream.close(ignore_errors=True)
        self.level.emit(0.)

    def failed(self,reason):
        self.shutdown(wait=False)
        self.error.emit(reason)

    def shutdown(self,wait=True):
        self.timeout.stop()
        self.pause()
        p,self.proc=self.proc,None
        was_ready=self.ready
        self.ready=False
        if p:
            if p.state()!=QProcess.ProcessState.NotRunning:
                self.retiring.add(p)
                def retired(*args):
                    self.retiring.discard(p)
                    p.deleteLater()
                p.finished.connect(retired)
                p.closeWriteChannel()
                if was_ready:
                    QTimer.singleShot(1600,p,p.kill)
                else:
                    p.kill()
            else:p.deleteLater()
        if wait:
            for child in list(self.retiring):
                if not child.waitForFinished(1600):
                    child.kill()
                    child.waitForFinished(1000)
