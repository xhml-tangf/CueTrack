# CueTrack

**English** · [简体中文](README.zh-CN.md)

**CueTrack is an offline teleprompter that follows your voice in Mandarin, English, or both in the same sentence.**

Read at your own pace. CueTrack highlights the words you’re saying and scrolls to the next sentence as you finish. If you go off script, skip ahead, or reread an earlier passage, it listens for a match to pick up where you resume. Speech recognition and script matching run locally.

**[Download CueTrack 1.2.0 for Windows x64](https://github.com/xhml-tangf/CueTrack/releases/download/v1.2.0/CueTrack-1.2.0-Windows-x64.zip)** · [Release notes and SHA-256](https://github.com/xhml-tangf/CueTrack/releases/tag/v1.2.0)

## How well does CueTrack keep up?

We played the same Mandarin–English recordings through four teleprompters in five offline configurations. **CueTrack found the right sentence in 24 of 24 attempts, 14 within two seconds.** Storm Teleprompter Plus had the next highest count with 12, including 7 within two seconds.

| Configuration | Located | Within 2 s | Median on hits | Mixed reading | Asides | Degraded asides |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **CueTrack** | **24/24** | **14/24** | 1.42 s | **8/8** | **8/8** | **8/8** |
| VoiceCue · Whisper | 9/24 | 3/24 | 3.64 s | 2/8 | 3/8 | 4/8 |
| VoiceCue · Zipformer | 9/24 | 5/24 | 1.90 s | 2/8 | 3/8 | 4/8 |
| Meeting Teleprompter | 3/24 | 3/24 | **0.45 s** | 1/8 | 1/8 | 1/8 |
| Storm Teleprompter Plus | 12/24 | 7/24 | 1.62 s | 6/8 | 5/8 | 1/8 |

CueTrack’s advantage in this test was staying on script across consecutive sentences. Meeting Teleprompter had the lowest median latency on the three sentences it located. Medians exclude misses, so each row measures a different set of sentences.

<details>
<summary>Recovery after asides, isolated starts, test setup and per-sentence data</summary>

- **Speed on shared hits.** On the 9 sentences both CueTrack and VoiceCue Whisper located, CueTrack was faster on 7, with a median lead of 790 ms. On shared hits with the other configurations, CueTrack trailed by a median of 47 ms (VoiceCue Zipformer, 9 hits), 48 ms (Meeting, 3) and 10 ms (Storm, 12).
- **After an aside.** In both the original and degraded recordings, the speaker resumed in sequence, skipped ahead, then went back. CueTrack located 6 of 6 targets after these interruptions, VoiceCue Whisper 4, VoiceCue Zipformer and Storm 2 each, and Meeting 0. These six attempts are included in the table.
- **Starting fresh.** We also put each of the eight continuous-reading sentences first in the script and reset recognition and tracking between clips. CueTrack, Meeting and Storm each located 5 of 8 within two seconds, VoiceCue Zipformer 2, and VoiceCue Whisper 1. This separate test is excluded from the table.
- **Recordings.** We replayed [SEAME conversational speech](https://huggingface.co/datasets/AudioLLMs/seame_dev_sge) in real time as 16 kHz mono audio. Eight sentences covered continuous bilingual reading. Eight others included asides. We replayed that second track with smoothing and brief drops in volume to simulate degraded audio. That gives 24 attempts across 16 distinct sentences.
- **Timing.** A hit required a new position update reaching at least the second Chinese character or English word of the correct sentence. Timing started at speech onset and ended at the next utterance or 0.5 seconds after the sentence ended, whichever came first. Previews, premature jumps and late updates did not count. Latency includes audio buffering, inference and matching, excluding warm-up and scrolling animations.
- **Configurations.** All runs used the same laptop with an RTX 5060 Laptop GPU. [CueTrack](https://github.com/xhml-tangf/CueTrack/tree/c8e90a5775da782d19f0910b0c8667e2da6894dfc1c2861418ac3820b113e9ab) ran R2T2 Q8 on Vulkan in 320 ms chunks. Our locally modified [VoiceCue](https://github.com/zms618/VoiceCue) ran either Whisper Small in Chinese mode (CUDA, 2 s chunks) or bilingual Zipformer (CPU, 100 ms chunks). [Meeting Teleprompter](https://github.com/pyzskw/meeting-teleprompter/tree/e62bb858381f9f2cdf7e4bb62e1ce9786f0ff920) used bilingual Zipformer INT8 (CPU, two threads, default level 3). [Storm Teleprompter Plus](https://github.com/html5syt/Storm-Teleprompter-Plus/tree/f345ae2f79d7222ce444664c9ca0e8b89f7e79de) used floating-point bilingual Zipformer (CPU, eight threads, audio supplied every 100 ms).
- **Scope.** We measured progress received by CueTrack’s UI and tracking state updates in the other apps. Each configuration ran once per recording. Some samples were used during CueTrack development. Models and hardware backends differed. This comparison predates the recovery improvements below and covers only the configurations listed.

[Per-sentence timings (CSV)](docs/tracking-comparison.csv) · Values are in milliseconds. `miss` means the deadline passed without a match. `early` marks a premature jump. Rows `clip0` through `clip7` are the isolated starts.

</details>

## Finding your place after going off script

In a separate test on eight recordings, **median recovery time for skips and rereads fell from 2.16 s to 1.53 s**. Both builds located 21 of 24 targets. The number recovered within 1.5 s rose from 4 to 10. Incorrect jumps across the full test fell from 6 to 2.

| Scenario | Before | After | Located in each build |
| --- | ---: | ---: | ---: |
| Reading in order, including the first sentence | 0.96 s | 1.00 s | 26/28 |
| Skipping ahead | 2.04 s | 1.85 s | 11/12 |
| Rereading an earlier sentence | 2.36 s | **1.36 s** | 10/12 |
| Resuming in order after an aside | 2.95 s | 2.96 s | 2/2 |

<details>
<summary>Hardware, timing and limitations</summary>

We replayed 54 target sentences assembled from [SEAME recordings](THIRD_PARTY.md) in real time on Windows with an RTX 5060 Laptop GPU, Vulkan and Youdao Confucius4-R2T2 Q8. The two builds capture the recovery changes during v1.2.0 development, before the final English pronunciation fixes.

Medians cover successful matches from speech onset until the UI received a position at or beyond the second character or word. Timing excludes model warm-up, physical microphone capture and animation. Switching sentences during an aside counted as an incorrect jump.

Some recordings were used for tuning. On a held-out set of short sentences, both builds recovered both forward skips and missed both rereads. Short lines, repeated openings and consecutive recognition errors can still make it hard to find your place.

In a separate [WSL + CUDA memory test](docs/UI.md#显存采样), median GPU memory usage across the entire RTX 5060 Laptop GPU was 3,162 MiB during bilingual tracking. Model warm-up took about 21.5 s.

</details>

## Windows portable edition

Extract the entire ZIP and double-click **CueTrack.exe**. Keep the `runtime` folder beside it. On first launch, review and accept [Youdao’s model license](https://github.com/netease-youdao/Confucius4-R2T2/blob/62757213befa282e7fbfe1bfde3c29577781527c/MODEL_LICENSE_zh) to download about 2.18 GB of Q8 weights from Hugging Face. Downloads can resume and are verified with SHA-256. Allow 5 GB of free space on your system drive. Once the model is ready, CueTrack can start offline.

The ZIP includes Python, Qt and the native recognition engine. You don’t need WSL or the CUDA toolkit. Voice tracking requires a Vulkan-capable GPU and driver. We recommend a dedicated GPU with at least 6 GB of VRAM. Performance varies by device. The executable is unsigned, so download it from this repository’s Releases and verify the checksum. [Build instructions (Chinese)](packaging/windows/BUILD.md)

![Script library and typography settings](docs/desktop.png)

## Using CueTrack

You can edit your script while the model loads. Both windows show progress. Select **就绪后跟稿** to start automatically when ready. **取消自动开始** cancels the automatic start and leaves the model loading. **停止加载** stops loading.

![Model preparation in both windows](docs/loading.png)

1. Create a script or import a plain-text TXT or Markdown file. CueTrack saves your scripts and reading position locally.
2. Choose a microphone and recognition language, then select **开始跟稿**. The microphone opens when tracking starts. The script library stays available alongside the always-on-top prompt.
3. Speak naturally. After an aside, read a few distinct words from the passage you want to resume.
4. The prompt highlights your current position and previews the full next sentence. Drag it below your camera for a video call, use the mouse wheel to change sentences, or hold Ctrl and scroll to resize the text. After pausing, select **释放显存** to free GPU memory while you edit.

![Current sentence and next-sentence preview](docs/prompt.png)

Open **提词样式** to adjust fonts, spacing, colors, animations, display and window size. [Full user guide (Chinese)](docs/UI.md)

## Repository map

| Directory | Contents |
| --- | --- |
| [src/cuetrack](src/cuetrack) | Desktop app. `app` contains the entry point, `ui` the windows, `audio` microphone capture, `asr` recognition, `alignment` script tracking, `storage` script and model management, and `assets` icons. |
| [native/windows](native/windows) | C sources for the Windows launcher and Vulkan recognition interface |
| [packaging/windows](packaging/windows/BUILD.md) | Dependency verification, compilation and ZIP packaging |
| [scripts](scripts) | Model downloads, WSL setup and command-line tracking |
| [tests](tests) | Unit tests and desktop replay checks |
| [benchmarks](benchmarks) | Audio preparation, tracking latency and recovery evaluation |
| [experiments](experiments) | Alternative engines including Whisper and Zipformer |
| [docs](docs) | User guide and screenshots |

The root launchers `CueTrack.cmd` and `cuetrack_ui.py` preserve existing Windows shortcuts. Run the commands below from the repository root. The portable ZIP excludes tests and experiments.

## Run from source

The development setup uses WSL and CUDA. You can skip this section if you downloaded the Windows ZIP.

We tested Windows x64, Python 3.12, WSL 2, an NVIDIA RTX 5060 Laptop GPU and CUDA 12. Windows runs the PySide6 interface and captures audio. WSL runs Youdao Confucius4-R2T2 Q8_0 in 320 ms chunks. Your default WSL distribution needs access to `nvidia-smi` and the mounted Windows project directory.

### 1. Windows project and model

Run these commands in PowerShell. Review the [upstream code and model licenses](THIRD_PARTY.md) before downloading.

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

### 2. Local recognition in WSL

In WSL, open the same repository root. Start with a Python 3.10 environment that has CUDA-enabled PyTorch and torchaudio. We tested 2.10.0+cu128. You also need Python venv, CMake, g++, curl, tar and development headers. The build script compiles the CPU and Python extensions locally and uses the upstream CUDA backend.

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

### 3. Launch and test

Double-click `CueTrack.cmd`. For terminal output, run the following in PowerShell from the project root.

~~~powershell
.\.venv\Scripts\python.exe -X utf8 cuetrack_ui.py
~~~

These basic checks work without a microphone or model.

~~~powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest -q
.\.venv\Scripts\python.exe -X utf8 -m tests.check_overlay --quick
~~~

To test skips, rereads and both windows with public recordings, review the [data sources](THIRD_PARTY.md) first.

~~~powershell
.\.venv\Scripts\python.exe -m benchmarks.paired_data
.\.venv\Scripts\python.exe -X utf8 -m tests.check_overlay
~~~

Other command-line tools also run as modules. In PowerShell, set `$env:PYTHONPATH = (Resolve-Path .\src).Path` and run `.\.venv\Scripts\python.exe -m scripts.script_follow --help`. In WSL, run `source scripts/stream_env.sh r2`, then `python -m benchmarks.paired_run --help`.

## Local data

The Windows ZIP stores your script library (`scripts.sqlite3`), preferences (`window.json`) and models (`models`) under `%LOCALAPPDATA%\CueTrack`. The source build uses `.local` in the project directory for scripts and preferences. These locations are separate and the files are unencrypted. Archived scripts remain on disk. The desktop app passes audio through local process pipes and does not save microphone recordings. Before sharing your whole desktop, check whether the prompt will be visible.

## License

Copyright © 2026 Edward

Original CueTrack code and documentation are licensed under the [GNU Affero General Public License, version 3 only](LICENSE) (`SPDX-License-Identifier: AGPL-3.0-only`). Commercial use is permitted. If you distribute a covered work, follow the license’s corresponding source requirements. If you modify the program and it supports remote interaction over a network, offer those users access to the corresponding source of your version under Section 13.

This program is distributed without any warranty. See [LICENSE](LICENSE) for the complete terms. Third-party components, weights and datasets retain their [own licenses](THIRD_PARTY.md).
