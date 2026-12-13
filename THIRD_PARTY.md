# 第三方代码、权重和测试数据

CueTrack 的 AGPL-3.0-only 授权适用于项目原创部分。第三方组件由各自权利人授权。仓库不随附第三方模型、原生库、字体或测试录音。

## Windows 免安装包 1.1.0

- [CueTrack 完整对应源码和构建脚本](https://github.com/xhml-tangf/CueTrack/tree/v1.1.0) · [源码 ZIP](https://github.com/xhml-tangf/CueTrack/archive/refs/tags/v1.1.0.zip)。本包包含应用的 Python 源文件。已发布的 v1.1.0 在 `windows` 目录提供启动器、原生接口源码和打包脚本。主分支整理后分别位于 `native/windows` 和 `packaging/windows`。
- Python Software Foundation 提供 [CPython 3.12.10 嵌入版](https://www.python.org/downloads/release/python-31210/)，声明见 `runtime/LICENSE.txt`。运行库来自官方 Windows 嵌入版和 PySide6 wheel，Microsoft Visual C++ 运行库归 Microsoft Corporation 所有。
- Qt、PySide6 和 Shiboken 6.9.3 © The Qt Company Ltd. 及贡献者。以 LGPL 第 3 版动态链接，许可正文及其包含的 GPL 第 3 版见 `licenses/LGPL-3.0.txt`。[Qt 6.9.3 对应源码及第三方声明](https://download.qt.io/archive/qt/6.9/6.9.3/submodules/)（qtbase、qtsvg、qttranslations）及 [PySide6 和 Shiboken 6.9.3 源码](https://code.qt.io/cgit/pyside/pyside-setup.git/tree/?h=v6.9.3)。退出程序后可在 `runtime` 下替换相应动态库和插件，允许为调试所作修改而进行逆向工程。
- [llama.cpp b13171](https://github.com/ggml-org/llama.cpp/releases/tag/b13171) 提供 ggml、llama、mtmd、Vulkan 后端和 LLVM OpenMP。[对应源码](https://github.com/ggml-org/llama.cpp/tree/b13171)及 MIT、LLVM OpenMP 许可见上游和 `licenses`。本包直接使用 GGUF 和原生 API，未随附有道推理代码或权重。首次下载前显示上游模型协议，原文保存在 `licenses/MODEL_LICENSE` 及 `licenses/MODEL_LICENSE_zh`。
- [PortAudio](https://www.portaudio.com/) 许可见 `licenses/PortAudio.txt`。其他 Python 包版本见 `licenses/packages.txt`，相应许可见 `runtime` 下各包的 `.dist-info` 目录。词典包装库 [cmudict 1.1.3 对应源码](https://pypi.org/project/cmudict/1.1.3/#files) 按 GPL-3.0-or-later 提供，词典本身的声明在 `runtime/cmudict/data/LICENSE`。

## 桌面端

- 界面使用 [PySide6 Essentials / Qt for Python](https://doc.qt.io/qtforpython-6/licenses.html)。使用或再分发时，请按实际采用的 Qt 模块核对 LGPL、GPL 或商业许可及第三方声明。
- 语音输入和文本处理使用 [sounddevice](https://github.com/spatialaudio/python-sounddevice)、[NumPy](https://numpy.org/doc/stable/license.html)、[pypinyin](https://github.com/mozillazg/python-pinyin)、[RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) 和 [cmudict](https://github.com/prosegrinder/python-cmudict)。词典数据另见 [CMU Pronouncing Dictionary](https://github.com/cmusphinx/cmudict)。
- Windows 依赖版本见 [requirements.txt](requirements.txt)。其中的 faster-whisper、CTranslate2、PyAV 和 huggingface-hub 供音频文件、下载工具和其他桌面实验使用。字体由系统提供。

## 本地模型与运行时

- [Confucius4-R2T2 源码](https://github.com/netease-youdao/Confucius4-R2T2/tree/62757213befa282e7fbfe1bfde3c29577781527c)附有 [Apache-2.0 代码许可](https://github.com/netease-youdao/Confucius4-R2T2/blob/62757213befa282e7fbfe1bfde3c29577781527c/LICENSE)。
- [模型和处理器](https://huggingface.co/netease-youdao/Confucius4-R2T2)与 [GGUF 权重](https://huggingface.co/netease-youdao/Confucius4-R2T2-GGUF)适用[网易有道模型使用许可协议](https://github.com/netease-youdao/Confucius4-R2T2/blob/62757213befa282e7fbfe1bfde3c29577781527c/MODEL_LICENSE)。使用者需自行核对其中的授权条件和限制，尤其是第 2.2 条的单独授权要求及再分发义务。CueTrack 的源码许可不替代模型许可。
- WSL 端另用 [llama.cpp](https://github.com/ggml-org/llama.cpp/tree/ad6c66839af3c5646fba8c6c2e2087a1e4e38948)、[PyTorch](https://github.com/pytorch/pytorch)、[Transformers](https://github.com/huggingface/transformers)、[Qwen ASR](https://github.com/QwenLM/Qwen3-ASR) 和 NVIDIA CUDA。安装说明见 [README](README.md)。

## 测试材料

桌面端的可选回放测试从 [SEAME](https://huggingface.co/datasets/AudioLLMs/seame_dev_sge) 获取中英混读片段。其他测试工具还可使用 [AISHELL-1](https://huggingface.co/datasets/knoveleng/aishell1-mandarin) 和 [LibriSpeech 测试子集](https://huggingface.co/datasets/hf-internal-testing/librispeech_asr_dummy)。使用这些材料前请查阅各数据集的访问和使用条件。
