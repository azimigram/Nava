"""Offline checks. No registry changes, media downloads or browser required."""

import io
import json
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
import nava
import setup


class NativeProtocol(unittest.TestCase):
    def test_short_reads_and_unicode(self):
        data = '{"action":"location","label":"آزمایش"}'.encode()
        packet = io.BytesIO(struct.pack("=I", len(data)) + data)
        with patch.object(nava.os, "read", lambda fd, n: packet.read(min(n, 2))):
            self.assertEqual(nava.receive()["label"], "آزمایش")

    def test_oversized_frame(self):
        with (
            patch.object(nava.os, "read", return_value=struct.pack("=I", 4097)),
            self.assertRaises(ValueError),
        ):
            nava.receive()

    def test_output_framing(self):
        buf = io.BytesIO()
        with patch.object(sys, "stdout") as stdout:
            stdout.buffer = buf
            nava.send("done", file="تصویر.mp4")
        data = buf.getvalue()
        self.assertEqual(struct.unpack("=I", data[:4])[0], len(data) - 4)
        self.assertEqual(json.loads(data[4:])["file"], "تصویر.mp4")

    def test_input_allowlist(self):
        for args in [
            ("example.com", "mp4", 720),
            ("12345678901", "exe", 360),
            ("abcde123456", "mp3", 360),
            ("a" * 11, "mp3", True),
            ("abc;rm -rf ", "mp3", 128),
            ("ab/cdefghij", "mp4", 720),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                nava.arguments(*args)

    def test_formats(self):
        for fmt, values in nava.FORMATS.items():
            for q in values:
                args = nava.arguments("aqz-KE-bpKQ", fmt, q)
                self.assertEqual(
                    args[-2:], ["--", "https://www.youtube.com/watch?v=aqz-KE-bpKQ"]
                )
                self.assertIn("--no-playlist", args)
                if fmt == "mp4":
                    self.assertIn(f"height<={q}", args[args.index("-f") + 1])
                    self.assertIn("--remux-video", args)
                else:
                    self.assertIn(str(q) + "K", args)

    def test_progress(self):
        with patch.object(nava, "send") as send:
            nava.progress("BYTES:none:25:NA:100")
            send.assert_called_with("download", track="audio", percent=25)
            nava.progress("BYTES:h264:20:NA:NA")
            send.assert_called_with("download", track="video", percent=-1)


class Files(unittest.TestCase):
    def setUp(self):
        ctx = tempfile.TemporaryDirectory()
        self.addCleanup(ctx.cleanup)
        self.root = Path(ctx.name).resolve()
        self.dest = self.root / "پوشه تست"
        self.dest.mkdir()
        patcher = patch.multiple(
            nava, ROOT=self.root, PREF=self.root / "download-path.txt"
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_save_and_reset(self):
        nava.save(self.dest)
        self.assertEqual(nava.destination(), self.dest)
        with self.assertRaises(OSError):
            nava.save(self.root / "missing")
        self.assertEqual(nava.destination(), self.dest)
        nava.PREF.unlink()
        self.assertEqual(nava.destination(), nava.default_folder())

    def test_no_overwrite_and_safe_title(self):
        for data in (b"first", b"second"):
            src = self.root / "media.mp3"
            src.write_bytes(data)
            name = nava.publish(
                src, self.dest, '../تست / :* |"<>?', "aqz-KE-bpKQ", "mp3"
            )
            self.assertEqual(Path(name).name, name)
            self.assertNotRegex(name, r'[/\\:"*|?<>]')
        self.assertIn(" (2).mp3", name)
        self.assertEqual(
            {p.read_bytes() for p in self.dest.iterdir()}, {b"first", b"second"}
        )

    def test_extract_only_requested_binary(self):
        package = self.root / "sample.zip"
        with zipfile.ZipFile(package, "w") as z:
            z.writestr("v1/bin/ffprobe.exe", b"test")
            z.writestr("../escaped.txt", b"other")
        setup.extract_tool(package, self.dest, ["ffprobe.exe"])
        self.assertFalse((self.root / "escaped.txt").exists())
        self.assertEqual((self.dest / "ffprobe.exe").read_bytes(), b"test")
        with self.assertRaises(ValueError):
            setup.verify(package, "0" * 64)

    def test_migration_verifies_local_copy(self):
        app = self.root / "NavaPython"
        old = self.root / "Nava" / "host"
        old.mkdir(parents=True)
        binary = old / "example.exe"
        binary.write_bytes(b"known")
        with (
            patch.multiple(setup, SUPPORT=self.root, APP=app),
            patch.object(setup.shutil, "which", return_value=None),
            patch.dict(setup.LOCAL_HASHES, {"example.exe": setup.sha256(binary)}),
        ):
            self.assertTrue(setup.copy_existing(self.dest, binary.name))
            self.assertEqual((self.dest / binary.name).read_bytes(), b"known")
            binary.write_bytes(b"changed")
            self.assertFalse(setup.copy_existing(self.dest, binary.name))

    def test_registration_consistency(self):
        setup.verify_origin()
        self.assertEqual(setup.ORIGIN, nava.ORIGIN)
        self.assertIn(
            setup.HOST,
            (setup.SOURCE / "extension/worker.js").read_text(encoding="utf8"),
        )
        for _, url, digest, _ in setup.TOOLS:
            self.assertTrue(url.startswith("https://"))
            self.assertRegex(digest, r"^[a-f0-9]{64}$")

    def test_windows_chrome_and_edge_registration(self):
        registry = MagicMock()
        keys = (
            r"Software\Google\Chrome\NativeMessagingHosts" + "\\" + setup.HOST,
            r"Software\Microsoft\Edge\NativeMessagingHosts" + "\\" + setup.HOST,
        )
        with (
            patch.dict(sys.modules, {"winreg": registry}),
            patch.multiple(setup, WINDOWS=True, APP=self.root),
        ):
            setup.register()
            self.assertEqual(
                [op.args[1] for op in registry.CreateKeyEx.call_args_list], list(keys)
            )
            self.assertEqual(registry.SetValueEx.call_count, 2)
            path = str(self.root / "native-host.json")
            registry.QueryValueEx.side_effect = [(path, 1), ("another-installation", 1)]
            setup.unregister()
            registry.DeleteKeyEx.assert_called_once_with(
                registry.HKEY_CURRENT_USER, keys[0], registry.KEY_WOW64_64KEY
            )

    def test_mac_install_and_removal_in_temporary_folder(self):
        support = self.root / "Application Support"
        app = support / "NavaPython"
        manifests = (
            support / "Google/Chrome/NativeMessagingHosts" / (setup.HOST + ".json"),
            support / "Microsoft Edge/NativeMessagingHosts" / (setup.HOST + ".json"),
        )
        with (
            patch.multiple(
                setup, WINDOWS=False, SUPPORT=support, APP=app, MAC_MANIFESTS=manifests
            ),
            patch.object(setup, "self_test") as check,
            patch.object(setup.subprocess, "run"),
        ):
            setup.install(Path(self.root / "homebrew/bin"))
            self.assertEqual(check.call_count, 2)
            for manifest in manifests:
                self.assertEqual(
                    json.loads(manifest.read_text())["allowed_origins"], [setup.ORIGIN]
                )
            self.assertTrue((app / "NavaHost").is_file())
            personal = app / "user file.txt"
            personal.write_bytes(b"keep")
            setup.uninstall()
            self.assertTrue(personal.exists())
            self.assertFalse(any(m.exists() for m in manifests))
            self.assertFalse((app / "NavaHost").exists())


if __name__ == "__main__":
    unittest.main()
