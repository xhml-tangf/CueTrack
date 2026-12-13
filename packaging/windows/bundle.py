# SPDX-License-Identifier: AGPL-3.0-only
"""Build only from an allow-list. No local scripts, caches, model or development tools."""
from hashlib import file_digest
from importlib.metadata import distribution
from pathlib import Path
from shutil import copyfile
import sys
import tempfile
import zipfile

BUILD = Path("build/win")
SITE = Path(sys.prefix) / "Lib/site-packages"
VERSION = "1.2.0"
NAME = f"CueTrack-{VERSION}-Windows-x64"
APP = {
    "alignment": ("recovery", "script_tracker", "spoken_forms", "spoken_tracker", "tracker"),
    "app": ("cuetrack_ui",),
    "asr": ("native", "overlay_engine", "reentry", "replay", "stream_r2"),
    "audio": ("overlay_audio",),
    "storage": ("cue_library", "model_store"),
    "ui": ("cue_appearance", "cue_art", "cue_feedback", "overlay_rows", "overlay_window"),
}


def copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    copyfile(src, dst)


def assemble(root):
    lib = root / "runtime"
    licences = root / "licenses"
    copy(BUILD / "CueTrack.exe", root / "CueTrack.exe")
    for name in ("LICENSE", "THIRD_PARTY.md", "docs/UI.md", "packaging/windows/START.md"):
        copy(Path(name), root / Path(name).name)
    for name in ("MODEL_LICENSE", "MODEL_LICENSE_zh", "LGPL-3.0.txt", "PortAudio.txt"):
        copy(Path("build/licenses") / name, licences / name)
    copy(BUILD/"llama.cpp-b13171/LICENSE", licences/"llama.cpp.txt")
    copy(BUILD/"LICENSE-LLVM-OpenMP", licences/"LLVM-OpenMP.txt")
    with zipfile.ZipFile(BUILD/"python.zip") as z:
        z.extractall(lib)
    (lib/"python312._pth").write_text("python312.zip\n.\napp\n", encoding="ascii")
    copy(Path("packaging/windows/desktop.py"), lib/"app/desktop.py")
    src = Path("src/cuetrack")
    dst = lib/"app/cuetrack"
    copy(src/"__init__.py", dst/"__init__.py")
    for package, modules in APP.items():
        for mod in ("__init__", *modules):
            path = Path(package) / (mod + ".py")
            copy(src/path, dst/path)
    for pattern in ("cue.dll", "mtmd.dll", "llama.dll", "ggml.dll", "ggml-base.dll",
                    "ggml-cpu-*.dll", "ggml-vulkan.dll", "libomp.dll"):
        files = list(BUILD.glob(pattern))
        if not files:
            raise FileNotFoundError(pattern)
        for src in files:
            copy(src, lib/"engine"/src.name)
    packages = ("numpy", "pypinyin", "rapidfuzz", "cmudict", "sounddevice", "cffi",
                "PySide6-Essentials", "shiboken6")
    versions = []
    for pkg in packages:
        dist = distribution(pkg)
        versions.append(f"{pkg}=={dist.version}")
        for file in dist.files:
            if ".." in file.parts or file.suffix in (".pyc", ".lib", ".pyi") or "__pycache__" in file.parts:
                continue
            if file.parts[0] == "PySide6" or "tests" in file.parts or "asio" in file.name:
                continue
            if file.name in ("INSTALLER", "RECORD", "REQUESTED", "direct_url.json"):
                continue
            if file.parts[0] == "shiboken6" and file.suffix == ".dll" and not file.name.startswith("shiboken"):
                continue
            copy(SITE/file, lib/file)
    (licences/"packages.txt").write_text("\n".join(versions)+"\n")
    qt = SITE/"PySide6"
    for pattern in ("msvcp140*.dll", "vcruntime140*.dll", "concrt140.dll"):
        for src in qt.glob(pattern):
            copy(src, lib/src.name)
    for file in ("__init__.py", "_config.py", "pyside6.abi3.dll", "plugins/platforms/qwindows.dll",
                 "plugins/platforms/qoffscreen.dll", "translations/qtbase_zh_CN.qm"):
        copy(qt/file, lib/"PySide6"/file)
    for name in ("Core", "Gui", "Widgets", "Network", "Svg"):
        for file in ("Qt"+name+".pyd","Qt6"+name+".dll"):
            copy(qt/file, lib/"PySide6"/file)


if __name__ == "__main__":
    out = Path("dist") / f"v{VERSION}"
    out.mkdir(exist_ok=True, parents=True)
    archive = out/(NAME+".zip")
    with tempfile.TemporaryDirectory(dir="build") as temp:
        root = Path(temp)/"CueTrack"
        assemble(root)
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for file in sorted(root.rglob("*")):
                if file.is_file():
                    z.write(file, file.relative_to(temp))
    with archive.open("rb") as f:
        digest = file_digest(f, "sha256").hexdigest()
    (out/"SHA256SUMS.txt").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    print(archive, archive.stat().st_size, digest)
