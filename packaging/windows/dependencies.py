# SPDX-License-Identifier: AGPL-3.0-only
"""Acquire the fixed Windows build inputs. Run from a clean checkout."""
from pathlib import Path
from hashlib import file_digest
import subprocess
import tarfile
import zipfile

build = Path("build/win")
lic = Path("build/licenses")


def fetch(url, path, sha):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        tmp = path.with_name(path.name + ".partial")
        subprocess.run(["curl.exe", "--fail", "--location", "--retry", "4", "--retry-all-errors",
                        "--proto", "=https", "-o", tmp, url], check=True)
        tmp.replace(path)
    with path.open("rb") as f:
        if file_digest(f, "sha256").hexdigest() != sha:
            raise ValueError(f"SHA-256 mismatch: {path}")
    return path


if __name__ == "__main__":
    fetch("https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip",
          build/"python.zip", "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3")
    gpu = fetch("https://github.com/ggml-org/llama.cpp/releases/download/b13171/llama-b13171-bin-win-vulkan-x64.zip",
                build/"vulkan.zip", "71436f810fce3195ce5f90603184cc14da31f5401c60d1624ef8c723ff74a0cd")
    with zipfile.ZipFile(gpu) as z:
        z.extractall(build)
    source = fetch("https://codeload.github.com/ggml-org/llama.cpp/tar.gz/refs/tags/b13171",
                   build/"llama.tar.gz", "87436fb8d5c089eb4949cb6cc5374108dfb30617b9f57cf4f886295cc4133499")
    with tarfile.open(source) as tar:
        members = [m for m in tar if m.name.startswith(("llama.cpp-b13171/include/",
                   "llama.cpp-b13171/ggml/include/", "llama.cpp-b13171/tools/mtmd/mtmd"))
                   or m.name == "llama.cpp-b13171/LICENSE"]
        tar.extractall(build, members, filter="data")
    fetch("https://raw.githubusercontent.com/spdx/license-list-data/main/text/LGPL-3.0-only.txt",
          lic/"LGPL-3.0.txt", "996af0513df21f7496288951c41428a03c174e9e4a9d63665c57d670f845ccb1")
    fetch("https://raw.githubusercontent.com/PortAudio/portaudio/v19.7.0/LICENSE.txt",
          lic/"PortAudio.txt", "ec52a1952d701f94e5135719a47376da4ee0b4a0201f1cafb49f61db6480ac3d")
    base = "https://raw.githubusercontent.com/netease-youdao/Confucius4-R2T2/62757213befa282e7fbfe1bfde3c29577781527c/"
    for name, sha in [("MODEL_LICENSE", "4d9321cdad58182faa878b015de7d60069881614ddd7571de70f751a9b8e3811"),
                      ("MODEL_LICENSE_zh", "18b438311ebb842c15a7c91d9dbb59034efdaf6fff0d105031ef7baf5eeed275")]:
        fetch(base + name, lic/name, sha)
