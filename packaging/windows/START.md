# CueTrack 1.2.0 · Windows x64

1. 将 ZIP 全部解压到本地文件夹，保留 runtime 目录。双击 CueTrack.exe。
2. 阅读并同意网易有道模型使用许可后，程序从 Hugging Face 下载约 2.18 GB 的 Confucius4-R2T2 Q8 权重。请在系统盘预留 5 GB。中断后再次启动可续传。
3. 选择麦克风后，可以点「就绪后跟稿」自动开始，或等「本地模型就绪」再开始。进度条显示当前步骤，首次预热会慢一些。之后可断网使用。

建议使用支持 Vulkan 的独立显卡，推荐至少 6 GB 显存并更新驱动。若没有兼容显卡，可以使用文稿库和手动翻句。无需单独安装 Python、WSL、CUDA 或下载模型文件。

文稿、偏好和模型分别在 %LOCALAPPDATA%\CueTrack 下的 scripts.sqlite3、window.json、models 中。更新时请解压到新文件夹，保留该数据目录。源码版与免安装版使用独立文稿库。

使用说明见 UI.md。许可、组件来源和源码下载见 LICENSE、THIRD_PARTY.md 和 licenses 文件夹。
