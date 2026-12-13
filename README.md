# CueTrack

**Windows 双句语音提词器** · 中文、英文和中英混读 · 本地 GPU 推理

把提词窗放到屏幕顶部的摄像头下方。第一句显示正在读的内容，第二句完整预览下文。读到哪一个字或英文单词，窗口就标到哪里。说完一句后，下一句平滑上移。

![CueTrack 文稿库与排版设置](docs/desktop.png)

## 使用方式

1. 新建文稿或导入 TXT、Markdown 纯文本文件。内容和阅读进度自动保存在本机。
2. 选择输入设备和识别语言，点击「开始跟稿」。文稿库和置顶提词窗可以同时显示。麦克风只在开始跟稿后打开。
3. 读到稿外内容时，跟稿器会等待新的匹配。重新念到稿内的句子时，可向前跳读或返回前文。连续的相同开头、长停顿和含糊发音仍可能影响定位。
4. 拖动提词窗调整位置，用滚轮翻句，按住 Ctrl 滚动调整字号。暂停后可点「释放显存」，继续编辑文稿。

![当前句和下一句的显示效果](docs/prompt.png)

在「提词样式」中调整字体、行距、配色、动画、屏幕和窗口尺寸。[完整操作说明](UI.md)

## 从源码运行

本仓库发布 Windows 桌面端源码。首次安装需要联网取得第三方依赖和权重，完成安装后可离线运行。仓库不含安装包、模型、GPU 运行库、麦克风录音或个人文稿。

已验证的环境为 Windows x64、Python 3.12、WSL 2、NVIDIA RTX 5060 Laptop 和 CUDA 12。Windows 使用 PySide6 显示界面和采集声音，WSL 运行有道 Confucius4-R2T2 Q8_0，按 320 ms 音频块流式识别。WSL 的默认发行版需要能执行 `nvidia-smi`，并能从 Windows 项目目录进入对应挂载路径。

### 1. Windows 项目和模型

在 PowerShell 中执行。下载前请先阅读[上游代码和模型许可](THIRD_PARTY.md)。

~~~powershell
git clone https://github.com/xhml-tangf/CueTrack.git
Set-Location CueTrack
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -X utf8 fetch_stream.py r2
git clone https://github.com/netease-youdao/Confucius4-R2T2.git results/stream/r2
git -C results/stream/r2 checkout 62757213befa282e7fbfe1bfde3c29577781527c
wsl.exe
~~~

### 2. WSL 本地识别引擎

在 WSL 中进入同一个仓库根目录。下面的环境配置以已有 CUDA 版 PyTorch 和 torchaudio 的 Python 3.10 环境为基础，测试使用 2.10.0+cu128。还需 Python venv、CMake、g++、curl、tar 和开发头文件。编译脚本为本机 CPU 和 Python 构建扩展，使用上游提供的 CUDA 后端。

~~~bash
nvidia-smi
python -c 'import torch, torchaudio; assert torch.cuda.is_available()'
python -m venv --system-site-packages ~/.venvs/cuetrack-r2
source ~/.venvs/cuetrack-r2/bin/activate
python -m pip install --no-deps qwen-asr==0.0.6
python -m pip install pybind11 pypinyin rapidfuzz cmudict==1.1.3 accelerate==1.12.0 transformers==4.57.6 sox soundfile librosa soynlp nagisa
mkdir -p results/stream/build
curl -fLsS https://codeload.github.com/ggml-org/llama.cpp/tar.gz/ad6c66839af3c5646fba8c6c2e2087a1e4e38948 | tar -xz -C results/stream/build
bash build_stream_r2.sh
source stream_env.sh r2
python -c 'from stream_r2 import R2; from spoken_tracker import SpokenTracker'
exit
~~~

### 3. 启动和检查

双击 `CueTrack.cmd`。排查启动问题时，在 Windows 项目目录使用下面的命令保留终端输出。

~~~powershell
.\.venv\Scripts\python.exe -X utf8 cuetrack_ui.py
~~~

不使用麦克风或模型的基础检查可单独运行。

~~~powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest -q
.\.venv\Scripts\python.exe -X utf8 check_overlay.py --quick
~~~

如需用公开录音测试跳读、回读和双窗口，先阅读[数据来源说明](THIRD_PARTY.md)，再运行以下命令。

~~~powershell
.\.venv\Scripts\python.exe paired_data.py
.\.venv\Scripts\python.exe -X utf8 check_overlay.py
~~~

## 本地数据

文稿库使用 `.local/scripts.sqlite3`，偏好设置写入 `.local/window.json`。这些文件没有加密，归档的文稿仍然保留。语音识别通过本地进程管道传输音频，桌面端不保存麦克风录音。分享整个桌面时，请先检查提词窗是否会被共享。

## 许可

Copyright © 2026 Edward

CueTrack 原创代码和随附文档采用 [GNU Affero General Public License **仅第 3 版**](LICENSE)（`SPDX-License-Identifier: AGPL-3.0-only`）。许可允许商业使用。分发受许可覆盖的程序时须遵守相应源码和许可条件。若修改后的程序支持通过网络与用户远程交互，须按第 13 条向这些用户提供获取该版本对应源码的机会。

This program is distributed without any warranty. See [LICENSE](LICENSE) for the complete terms. Third-party components, weights and datasets retain their [own licenses](THIRD_PARTY.md).
