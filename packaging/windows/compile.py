# SPDX-License-Identifier: AGPL-3.0-only
"""Run from the project root. Generate import libraries from the pinned upstream DLLs."""
from pathlib import Path
import os
import subprocess
import sys
sys.path.insert(0, "build/compiler")
import pefile

build = Path("build/win")
headers = build / "llama.cpp-b13171"
zig = Path("build/compiler/ziglang/zig.exe").resolve()
os.environ["ZIG_GLOBAL_CACHE_DIR"] = str(Path("build/zig-cache").resolve())
os.environ["ZIG_LOCAL_CACHE_DIR"] = str(Path("build/zig-local").resolve())
defs = []
for name in ("ggml", "ggml-base", "llama", "mtmd"):
    dll = build / (name + ".dll")
    pe = pefile.PE(str(dll), fast_load=True)
    pe.parse_data_directories(directories=[0])
    exports = [s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols if s.name and s.name.startswith((b"llama_",b"ggml_",b"mtmd_"))]
    path = build / (name + ".def")
    path.write_text("LIBRARY " + dll.name + "\nEXPORTS\n" + "\n".join(exports) + "\n")
    lib = build / (name + ".lib")
    subprocess.run([zig, "dlltool", "-m", "i386:x86-64", "-d", path, "-l", lib],check=True)
    defs.append(lib)
cc = [zig, "cc", "-target", "x86_64-windows-gnu", "-O2", "-s"]
subprocess.run([*cc, "-shared", "native/windows/decode.c", *defs, "-I", headers/"include",
                "-I", headers/"ggml/include", "-I", headers/"tools/mtmd", "-o", build/"cue.dll"],check=True)
(build/"icon.rc").write_text('1 ICON "src/cuetrack/assets/cuetrack.ico"\n')
subprocess.run([*cc, "-municode", "-Wl,--subsystem,windows", "native/windows/launcher.c", build/"icon.rc", "-o", build/"CueTrack.exe"],check=True)
