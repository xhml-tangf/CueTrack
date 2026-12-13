# CueTrack

[English](README.md) · **简体中文**

**CueTrack 是一款离线提词器，支持中文、英文和中英混读的实时语音跟稿。**

你按自己的节奏读，CueTrack 实时标出读到的字词并自动翻句。临时插话、跳过几句或回头重读时，它会根据后续语音重新定位。语音识别和文稿匹配都在本机完成，模型下载后可离线使用。

**[下载 CueTrack 1.2.0 · Windows x64](https://github.com/xhml-tangf/CueTrack/releases/download/v1.2.0/CueTrack-1.2.0-Windows-x64.zip)** · [发布说明和 SHA-256](https://github.com/xhml-tangf/CueTrack/releases/tag/v1.2.0)

## 同录音横向对比

我们用同一组中英混读录音测试了 4 款提词器的 5 种离线配置。**CueTrack 在 24 次朗读中全部定位到目标句，其中 14 次用时不超过 2 秒。** 其余配置中，Storm Teleprompter Plus 跟上的句子最多，共 12 句，其中 7 句用时不超过 2 秒。

| 配置 | 定位成功 | 2 秒内定位 | 成功时中位耗时 | 混读顺读 | 插话原声 | 插话受损 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **CueTrack** | **24/24** | **14/24** | 1.42 秒 | **8/8** | **8/8** | **8/8** |
| VoiceCue · Whisper | 9/24 | 3/24 | 3.64 秒 | 2/8 | 3/8 | 4/8 |
| VoiceCue · Zipformer | 9/24 | 5/24 | 1.90 秒 | 2/8 | 3/8 | 4/8 |
| Meeting Teleprompter | 3/24 | 3/24 | **0.45 秒** | 1/8 | 1/8 | 1/8 |
| Storm Teleprompter Plus | 12/24 | 7/24 | 1.62 秒 | 6/8 | 5/8 | 1/8 |

CueTrack 的优势在于连续跟上更多句子。Meeting Teleprompter 在命中的 3 句上中位耗时最短。各行的中位数仅统计成功定位的句子，样本不同。

<details>
<summary>插话后找回、逐句重置、测试配置与逐句数据</summary>

- **同句速度**　只比较双方都跟上的句子。与 VoiceCue Whisper 共同定位的 9 句中，CueTrack 有 7 句更快，逐句耗时差的中位数为领先 790 毫秒。与另外三种配置相比，CueTrack 分别慢 47 毫秒（VoiceCue Zipformer，9 句）、48 毫秒（Meeting，3 句）和 10 毫秒（Storm，12 句），同样取逐句差值的中位数。
- **插话后找回**　原声和受损录音各有一次顺接、跳读和回读。6 次插话结束后，CueTrack 定位到 6 个目标句，VoiceCue Whisper 为 4 个，VoiceCue Zipformer 和 Storm 各 2 个，Meeting 为 0 个。这 6 次已计入上表。
- **逐句重置**　把顺读组的 8 句分别放到稿首，每次重置识别和跟稿状态。2 秒内，CueTrack、Meeting 和 Storm 各命中 5 句，VoiceCue Zipformer 命中 2 句，VoiceCue Whisper 命中 1 句。此组单独统计。
- **录音**　[SEAME 真人会话](https://huggingface.co/datasets/AudioLLMs/seame_dev_sge)，16 kHz 单声道，原速回放。顺读组 8 句，插话组另有 8 句，受损组复用插话组音频，做平滑处理并短暂降低音量。共 16 个不同的目标句，受损组模拟信号不清晰。
- **计时**　从发声到跟稿位置首次更新至正确句的第 2 个汉字或英文单词及以后。以句尾后 0.5 秒和下一段起声中较早者为截止时间。预显示、提前误跳和超时都不算命中。计入音频分块、推理和匹配，排除预热和滚动动画。
- **配置**　同一台 RTX 5060 Laptop 电脑。[CueTrack](https://github.com/xhml-tangf/CueTrack/tree/c8e90a5775da782d19f0910b0c8667e2da6894dfc1c2861418ac3820b113e9ab) 使用 R2T2 Q8、Vulkan GPU、320 毫秒分块。[VoiceCue](https://github.com/zms618/VoiceCue) 为本地调整版，分别使用 Whisper Small 中文模式（CUDA，2 秒分块）和双语 Zipformer（CPU，100 毫秒分块）。[Meeting Teleprompter](https://github.com/pyzskw/meeting-teleprompter/tree/e62bb858381f9f2cdf7e4bb62e1ce9786f0ff920) 使用双语 Zipformer INT8（CPU，2 线程，默认第 3 档）。[Storm Teleprompter Plus](https://github.com/html5syt/Storm-Teleprompter-Plus/tree/f345ae2f79d7222ce444664c9ca0e8b89f7e79de) 使用双语 Zipformer 浮点模型（CPU，8 线程，每 100 毫秒送入音频）。
- **范围**　CueTrack 记录界面收到的进度，其他项目记录跟稿状态更新。每种配置每段跑一次，部分样本用于 CueTrack 开发。不同模型和硬件后端都会影响成绩。本次横测早于下方的脱稿找回优化，未测试商业产品。

[逐句计时 CSV](docs/tracking-comparison.csv) · 数值单位为毫秒，`miss` 表示未按时定位，`early` 表示提前误跳。`clip0` 至 `clip7` 为逐句重置组。

</details>

## CueTrack 脱稿找回优化

另用 8 段录音对比 CueTrack 优化前后的表现。跳读和回读的**找回时间中位数从 2.16 秒降至 1.53 秒**。24 次跳读和回读中，两版均找回 21 次，其中 1.5 秒内找回的次数从 4 次增至 10 次。整组回放中，误跳从 6 次减少到 2 次。

| 场景 | 优化前中位数 | 优化后中位数 | 成功定位次数（两版相同） |
| --- | ---: | ---: | ---: |
| 顺读（含首句） | 0.96 秒 | 1.00 秒 | 26/28 |
| 向前跳读 | 2.04 秒 | 1.85 秒 | 11/12 |
| 往回读 | 2.36 秒 | **1.36 秒** | 10/12 |
| 插话后按顺序接读 | 2.95 秒 | 2.96 秒 | 2/2 |

<details>
<summary>测试环境、计时方式与局限</summary>

在 Windows 上使用 RTX 5060 Laptop GPU、Vulkan 和有道 Confucius4-R2T2 Q8，原速回放 8 段由 [SEAME 真人会话](THIRD_PARTY.md) 拼接的录音，共 54 个目标句。对照的是 v1.2.0 开发期间的脱稿找回优化，测试早于最后的英文读法修复。

从目标句起声计时，到提词窗收到该句至少第 2 个字词的定位为止。中位数只统计成功定位的样本，不含模型预热、麦克风采集和翻句动画。插话期间切句也计入误跳。

部分录音用于调试。独立短句盲测中，两版都找回了两次跳读，漏掉了两次回读。短句、重复开头和连续识别错误仍可能影响定位。

另一次 [WSL + CUDA 显存测试](docs/UI.md#显存采样)中，RTX 5060 Laptop 在混读跟稿时的整卡显存占用中位数为 3,162 MiB，模型预热约 21.5 秒。

</details>

## Windows 免安装版

完整解压后双击 **CueTrack.exe**，保留旁边的 `runtime` 文件夹。首次阅读并同意[有道模型许可](https://github.com/netease-youdao/Confucius4-R2T2/blob/62757213befa282e7fbfe1bfde3c29577781527c/MODEL_LICENSE_zh)后，程序会从 Hugging Face 自动下载约 2.18 GB 的 Q8 权重，支持分块续传和 SHA-256 校验。建议系统盘预留 5 GB。等到「本地模型就绪」即可使用，之后可以离线启动。

免安装版自带 Python、Qt 和原生识别引擎，无需 WSL 或 CUDA 工具包。语音跟稿需要支持 Vulkan 的显卡和驱动，推荐 6 GB 以上独显。已在 RTX 5060 Laptop 上验证。其他设备的实时性能取决于硬件。程序未做代码签名，请从本仓库的 Releases 获取并核对校验值。[构建说明](packaging/windows/BUILD.md)

![CueTrack 文稿库与排版设置](docs/desktop.png)

## 使用方式

模型准备期间，控制台和提词窗会显示当前步骤和进度。可以先编辑文稿，也可以点「就绪后跟稿」让它准备好后自动开始。点「取消自动开始」仍会在后台加载，点「停止加载」则停止本轮准备。

![两个窗口中的启动进度](docs/loading.png)

1. 新建文稿或导入 TXT、Markdown 纯文本文件。内容和阅读进度自动保存在本机。
2. 选择输入设备和识别语言，点击「开始跟稿」。文稿库和置顶提词窗可以同时显示。麦克风只在开始跟稿后打开。
3. 读到稿外内容时，跟稿器会等待新的匹配。重新念到稿内的句子时，可向前跳读或返回前文。连续的相同开头、长停顿和含糊发音仍可能影响定位。
4. 提词窗高亮当前字词，完整预览下一句。视频会议时可将窗口拖到摄像头下方。用滚轮翻句，按住 Ctrl 滚动调整字号。暂停后可点「释放显存」，继续编辑文稿。

![当前句和下一句的显示效果](docs/prompt.png)

在「提词样式」中调整字体、行距、配色、动画、屏幕和窗口尺寸。[完整操作说明](docs/UI.md)

## 仓库导航

| 目录 | 内容 |
| --- | --- |
| [src/cuetrack](src/cuetrack) | 桌面程序。应用入口在 `app`，窗口在 `ui`，音频采集在 `audio`，语音识别在 `asr`，跟稿算法在 `alignment`，文稿和模型管理在 `storage`，图标在 `assets`。 |
| [native/windows](native/windows) | Windows 启动器和 Vulkan 识别接口的 C 源码 |
| [packaging/windows](packaging/windows/BUILD.md) | Windows 构建说明、依赖校验、编译和 ZIP 打包脚本 |
| [scripts](scripts) | 模型下载、WSL 环境配置和命令行跟稿 |
| [tests](tests) | 单元测试和桌面回放检查 |
| [benchmarks](benchmarks) | 测试音频准备、跟稿延迟和脱稿找回评测 |
| [experiments](experiments) | Whisper、Zipformer 等备选引擎与多模型实验 |
| [docs](docs) | 操作说明与界面截图 |

根目录的 `CueTrack.cmd` 和 `cuetrack_ui.py` 保留原有启动方式。开发时从仓库根目录执行以下命令。实验和测试不随免安装版分发。

## 从源码运行

下方是开发和实验用的 WSL + CUDA 路线。使用上述免安装版可跳过本节。

已验证的环境为 Windows x64、Python 3.12、WSL 2、NVIDIA RTX 5060 Laptop 和 CUDA 12。Windows 使用 PySide6 显示界面和采集声音，WSL 运行有道 Confucius4-R2T2 Q8_0，按 320 ms 音频块流式识别。WSL 的默认发行版需要能执行 `nvidia-smi`，并能从 Windows 项目目录进入对应挂载路径。

### 1. Windows 项目和模型

在 PowerShell 中执行。下载前请先阅读[上游代码和模型许可](THIRD_PARTY.md)。

~~~powershell
git clone https://github.com/xhml-tangf/CueTrack.git
Set-Location CueTrack
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -X utf8 -m scripts.fetch_stream r2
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
bash scripts/build_stream_r2.sh
source scripts/stream_env.sh r2
python -c 'from cuetrack.asr.stream_r2 import R2; from cuetrack.alignment.spoken_tracker import SpokenTracker'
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
.\.venv\Scripts\python.exe -X utf8 -m tests.check_overlay --quick
~~~

如需用公开录音测试跳读、回读和双窗口，先阅读[数据来源说明](THIRD_PARTY.md)，再运行以下命令。

~~~powershell
.\.venv\Scripts\python.exe -m benchmarks.paired_data
.\.venv\Scripts\python.exe -X utf8 -m tests.check_overlay
~~~

其他命令行工具也按模块运行。在 PowerShell 中先执行 `$env:PYTHONPATH = (Resolve-Path .\src).Path`，再用 `.\.venv\Scripts\python.exe -m scripts.script_follow --help` 查看参数。在 WSL 中，`source scripts/stream_env.sh r2` 已设置模块路径，可用 `python -m benchmarks.paired_run --help` 查看评测选项。

## 本地数据

免安装版将文稿库 `scripts.sqlite3`、偏好设置 `window.json` 及模型目录 `models` 保存在 `%LOCALAPPDATA%\CueTrack`。源码版使用项目下的 `.local` 存放文稿和偏好。两者独立。这些文件没有加密，归档的文稿仍然保留。语音识别通过本地进程管道传输音频，桌面端不保存麦克风录音。分享整个桌面前，请检查提词窗是否会被共享。

## 许可

Copyright © 2026 Edward

CueTrack 原创代码和随附文档采用 [GNU Affero General Public License **仅第 3 版**](LICENSE)（`SPDX-License-Identifier: AGPL-3.0-only`）。许可允许商业使用。分发受许可覆盖的程序时须遵守相应源码和许可条件。若修改后的程序支持通过网络与用户远程交互，须按第 13 条向这些用户提供获取该版本对应源码的机会。

This program is distributed without any warranty. See [LICENSE](LICENSE) for the complete terms. Third-party components, weights and datasets retain their [own licenses](THIRD_PARTY.md).
