# SPDX-License-Identifier: AGPL-3.0-only
"""No network needed. Verify resume, offline startup and corrupt transfers."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from cuetrack.storage import model_store as store


class DownloadTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.target = self.root / "a.gguf"
        self.content = b"abcdefghijkl"
        self.meta = ("a.gguf", len(self.content), hashlib.sha256(self.content).hexdigest())
        self.enterContext(mock.patch.multiple(store, FILES=[self.meta], TOTAL=12, BLOCK=4))

    def prepare(self):
        store.prepare(lambda *_: None, self.root)

    def test_verified_cache_never_needs_network(self):
        self.target.write_bytes(self.content)
        with mock.patch.object(store, "urlopen") as opened:
            self.prepare()
            opened.assert_not_called()

    def test_resumes_only_missing_blocks(self):
        for start in (0, 8):
            (self.root / f"a.gguf.{start}.part").write_bytes(self.content[start:start+4])
        with mock.patch.object(store, "urlopen") as opened:
            response = opened.return_value.__enter__.return_value
            response.headers = {"Content-Range": "bytes 4-7/12"}
            response.read.return_value = b"efgh"
            self.prepare()
            opened.assert_called_once()
            self.assertEqual(opened.call_args.args[0].get_header("Range"), "bytes=4-7")
        self.assertEqual(self.target.read_bytes(), self.content)
        self.assertEqual(list(self.root.iterdir()), [self.target])

    def test_corruption_never_installed(self):
        for start in (0, 4, 8):
            (self.root / f"a.gguf.{start}.part").write_bytes(b"xxxx")
        with self.assertRaises(OSError):
            self.prepare()
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_wrong_range_never_cached(self):
        with mock.patch.object(store, "urlopen") as opened, mock.patch.object(store.time, "sleep"):
            response = opened.return_value.__enter__.return_value
            response.headers = {"Content-Range": "bytes 4-7/12"}
            with self.assertRaises(OSError):
                store.part("https://example.org/model", self.root / "a.part", 0, 12)
            response.read.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])
