# 构建 Windows x64 免安装包

普通用户请使用 [Release](https://github.com/xhml-tangf/CueTrack/releases)。以下步骤供开发者在干净的 Windows x64 检出目录中执行，使用 CPython 3.12 x64 和系统 curl.exe。构建无需 WSL 或模型。请勿在装有个人资料的文件夹内收集整个目录。

~~~powershell
py -3.12 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --only-binary=:all: numpy==2.5.5 pypinyin==0.55.0 rapidfuzz==3.14.3 cmudict==1.1.3 sounddevice==0.5.3 cffi==2.1.1 PySide6-Essentials==6.9.3
& $python -m pip install --only-binary=:all: --target build/compiler ziglang==0.14.1 pefile==2024.8.26
& $python packaging/windows/dependencies.py
& $python packaging/windows/compile.py
& $python packaging/windows/bundle.py
~~~

从仓库根目录运行以上命令。原生源码在 [native/windows](../../native/windows)，桌面模块在 [src/cuetrack](../../src/cuetrack)。每步应正常退出。dependencies.py 核对 Python 嵌入版、llama.cpp b13171、头文件和许可文件的 SHA-256。compile.py 使用 Zig 的 Windows C 工具链生成 CueTrack.exe 和 cue.dll。bundle.py 只收集程序需要的文件，输出 ZIP 及 SHA256SUMS.txt 到 dist。模型下载器固定了两份 GGUF 的仓库版本、文件长度和 SHA-256。

验证时将 dist/v1.2.0 下的 ZIP 解压到全新目录，在独立 Windows 用户配置下启动 CueTrack.exe。检查模型许可、取消与续传、离线重启、提词窗和文稿库、麦克风选择与显存释放。程序与识别工作进程通过管道传输声音、模型加载状态和跟稿进度。Windows 原生适配器使用与 WSL 版相同的 320 ms 分块、稳定前缀、纠偏保护和跟稿器，识别后端不同，两者的逐字输出可能略有差异。
