"""Install the unpacked extension and register its per-user native messaging host."""

import base64
import hashlib
import json
import os
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
WINDOWS = sys.platform == "win32"
SUPPORT = (
    Path(os.environ["LOCALAPPDATA"])
    if WINDOWS
    else Path.home() / "Library" / "Application Support"
)
APP = SUPPORT / "NavaPython"
HOST = "ir.nava.python_download"
REGKEYS = (
    "Software\\Google\\Chrome\\NativeMessagingHosts\\" + HOST,
    "Software\\Microsoft\\Edge\\NativeMessagingHosts\\" + HOST,
)
MAC_MANIFESTS = (
    SUPPORT / "Google" / "Chrome" / "NativeMessagingHosts" / (HOST + ".json"),
    SUPPORT / "Microsoft Edge" / "NativeMessagingHosts" / (HOST + ".json"),
)
ORIGIN = "chrome-extension://ccipkdlkapaceahimnpiejjjbiacocja/"
PY_SHA = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"

# Pinned unpacked files for upgrades and migration from the offline release.
# Always verify the copy in the staging directory before executing anything.
LOCAL_HASHES = {
    "yt-dlp.exe": "4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6",
    "deno.exe": "0c4af03c7512cd49fb3133539a75d4df13359ea4dc60fbf0029c8303ec061b88",
    "ffmpeg.exe": "3256173f3f8bffd7df12227c68adf68025edb1832273a9530688a7bb1ed8edec",
    "ffprobe.exe": "f0d36ecbbdd3bcfac3efa078c96c7271c2e68b3810595552ac3b7f17e9a65c52",
}

# Download only standalone releases. Extract exactly the named binaries.
TOOLS = [
    (
        "yt-dlp.exe",
        "https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp.exe",
        "4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6",
        ["yt-dlp.exe"],
    ),
    (
        "deno.zip",
        "https://github.com/denoland/deno/releases/download/v2.9.9/deno-x86_64-pc-windows-msvc.zip",
        "efdeb5d780faba02b4af2dddaaae6b360c188f97f0e43774df56e0240b7aeade",
        ["deno.exe"],
    ),
    (
        "ffmpeg.zip",
        "https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.0.2-essentials_build.zip",
        "60f467265b1e312373dbcd92200c2618a74850f98d3d078e94296bb3fa2047ba",
        ["ffmpeg.exe", "ffprobe.exe"],
    ),
]


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(file, expected):
    if sha256(file) != expected:
        raise ValueError("SHA-256 mismatch for " + file.name)


def fetch(url, target):
    curl = Path(os.environ["SystemRoot"]) / "System32" / "curl.exe"
    subprocess.run(
        [
            str(curl),
            "--fail",
            "--location",
            "--proto",
            "=https",
            "--retry",
            "2",
            "--connect-timeout",
            "25",
            "--max-time",
            "1200",
            "--output",
            str(target),
            url,
        ],
        check=True,
    )


def extract_tool(package, target, members):
    if package.suffix == ".exe":
        shutil.copyfile(package, target / members[0])
        return
    with zipfile.ZipFile(package) as archive:
        for name in members:
            files = [f for f in archive.namelist() if f.rsplit("/", 1)[-1] == name]
            if len(files) != 1:
                raise ValueError("Missing or ambiguous archive member: " + name)
            with archive.open(files[0]) as src, (target / name).open("wb") as dst:
                shutil.copyfileobj(src, dst)


def copy_existing(target, item):
    candidates = [APP / "bin" / item, SUPPORT / "Nava" / "host" / item]
    external = shutil.which(item)
    if external:
        candidates.append(Path(external))
    for path in candidates:
        if not path.is_file():
            continue
        try:
            shutil.copyfile(path, target / item)
            if sha256(target / item) == LOCAL_HASHES[item]:
                return True
        except OSError:
            continue
    return False


def windows_payload(stage, python_zip):
    verify(python_zip, PY_SHA)
    shutil.copyfile(python_zip, stage / "python.zip")
    with zipfile.ZipFile(stage / "python.zip") as archive:
        archive.extractall(stage / "runtime")
    target = stage / "bin"
    target.mkdir()
    for name, url, digest, members in TOOLS:
        if all(copy_existing(target, item) for item in members):
            print("Reusing verified files for", name, flush=True)
        else:
            print("Downloading and checking", name, flush=True)
            package = stage / name
            fetch(url, package)
            verify(package, digest)
            extract_tool(package, target, members)
            package.unlink()
    (stage / "NavaHost.cmd").write_bytes(
        b"@echo off\r\nsetlocal DisableDelayedExpansion\r\n"
        b'"%~dp0runtime\\python.exe" -I -B "%~dp0nava.py" "%~1"\r\n'
    )
    return target, "NavaHost.cmd"


def mac_payload(stage, bindir):
    if not bindir.is_absolute():
        raise ValueError("Expected an absolute Homebrew bin directory")
    (stage / "brew-bin.txt").write_text(str(bindir), encoding="utf8")
    host = stage / "NavaHost"
    host.write_text(
        "#!/bin/bash\nexec "
        + shlex.quote(str(bindir / "python3"))
        + ' -I -B "$(dirname "$0")/nava.py" "$@"\n',
        encoding="utf8",
    )
    host.chmod(0o700)
    return bindir, "NavaHost"


def verify_origin():
    manifest = json.loads(
        (SOURCE / "extension/manifest.json").read_text(encoding="utf8")
    )
    key = hashlib.sha256(base64.b64decode(manifest["key"])).hexdigest()[:32]
    extension_id = "".join(chr(97 + int(d, 16)) for d in key)
    if ORIGIN != "chrome-extension://" + extension_id + "/":
        raise ValueError("Extension ID does not match the native host.")


def self_test(launcher):
    payload = b'{"action":"location"}'
    reply = subprocess.run(
        [str(launcher), ORIGIN],
        input=struct.pack("=I", len(payload)) + payload,
        stdout=subprocess.PIPE,
        check=True,
        timeout=30,
    ).stdout
    if (
        len(reply) < 4
        or struct.unpack("=I", reply[:4])[0] != len(reply) - 4
        or json.loads(reply[4:]).get("state") != "location"
    ):
        raise RuntimeError("Native host self-test failed.")


def register():
    path = APP / "native-host.json"
    if WINDOWS:
        import winreg

        for regkey in REGKEYS:
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER,
                regkey,
                0,
                winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY,
            ) as key:
                winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(path))
    else:
        for manifest in MAC_MANIFESTS:
            manifest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                dir=manifest.parent, delete=False
            ) as stream:
                stream.write(path.read_bytes())
            os.replace(stream.name, manifest)


def unregister():
    if WINDOWS:
        import winreg

        for regkey in REGKEYS:
            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    regkey,
                    0,
                    winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
                ) as key:
                    owned = winreg.QueryValueEx(key, "")[0] == str(
                        APP / "native-host.json"
                    )
                if owned:
                    winreg.DeleteKeyEx(
                        winreg.HKEY_CURRENT_USER, regkey, winreg.KEY_WOW64_64KEY
                    )
            except FileNotFoundError:
                pass
    else:
        for manifest in MAC_MANIFESTS:
            if manifest.is_file() and json.loads(
                manifest.read_text(encoding="utf8")
            ).get("path") == str(APP / "NavaHost"):
                manifest.unlink()


def install(dependency):
    verify_origin()
    SUPPORT.mkdir(parents=True, exist_ok=True)
    if (
        APP.exists()
        and any(APP.iterdir())
        and not (APP / "installed-files.json").is_file()
    ):
        raise RuntimeError(
            "Installation folder already contains unrelated files: " + str(APP)
        )
    with tempfile.TemporaryDirectory(dir=SUPPORT, prefix="Nava-stage-") as tmp:
        stage = Path(tmp)
        bindir, launcher = (windows_payload if WINDOWS else mac_payload)(
            stage, dependency
        )
        for tool, option in [
            ("ffmpeg", "-version"),
            ("ffprobe", "-version"),
            ("yt-dlp", "--version"),
            ("deno", "--version"),
        ]:
            executable = bindir / (tool + ".exe" if WINDOWS else tool)
            subprocess.run(
                [str(executable), option],
                check=True,
                stdout=subprocess.DEVNULL,
                timeout=90,
            )
        (stage / "extension").mkdir()
        for item in (SOURCE / "extension").iterdir():
            if (
                item.is_file()
                and not item.name.startswith(".")
                and not item.is_symlink()
            ):
                shutil.copyfile(item, stage / "extension" / item.name)
        shutil.copyfile(SOURCE / "host/nava.py", stage / "nava.py")
        shutil.copyfile(SOURCE / "docs/Guide.html", stage / "Guide.html")
        manifest = {
            "name": HOST,
            "description": "Nava for Chrome and Edge",
            "path": str(APP / launcher),
            "type": "stdio",
            "allowed_origins": [ORIGIN],
        }
        (stage / "native-host.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf8"
        )
        self_test(stage / launcher)
        files = [
            p.relative_to(stage).as_posix() for p in stage.rglob("*") if p.is_file()
        ]
        (stage / "installed-files.json").write_text(
            json.dumps(sorted(files)), encoding="utf8"
        )
        for sub in (APP / "extension", APP / "bin", APP / "runtime"):
            if sub.is_symlink():
                raise RuntimeError("Refusing symlink: " + str(sub))
        APP.mkdir(exist_ok=True)
        for item in ["installed-files.json", *files]:
            (APP / item).parent.mkdir(parents=True, exist_ok=True)
            os.replace(stage / item, APP / item)
    self_test(APP / launcher)
    register()
    # Do not send a non-ASCII username through a legacy Windows console codec.
    folder = (
        r"%LOCALAPPDATA%\NavaPython\extension"
        if WINDOWS
        else "~/Library/Application Support/NavaPython/extension"
    )
    print("Nava is ready. Load this folder in Chrome or Edge:", folder)


def uninstall():
    unregister()
    record = APP / "installed-files.json"
    if not record.exists():
        print("No installed file list was found. No files removed.")
        return
    owned = [APP / name for name in json.loads(record.read_text(encoding="utf8"))]
    if any(not path.resolve().is_relative_to(APP.resolve()) for path in owned):
        raise ValueError("Invalid installed file path")
    for path in owned + [APP / "download-path.txt", record]:
        path.unlink(missing_ok=True)
    for directory in sorted(
        {p.parent for p in owned} | {APP}, key=lambda p: len(p.parts), reverse=True
    ):
        if directory.is_dir() and not any(directory.iterdir()):
            directory.rmdir()
    print("Nava removed. Media files and Homebrew packages were kept.")


if __name__ == "__main__":
    if sys.platform not in ("win32", "darwin") or (not WINDOWS and os.geteuid() == 0):
        raise SystemExit("Use a regular account on Windows or macOS.")
    if not WINDOWS:
        os.umask(0o077)
    if sys.argv[1:2] == ["uninstall"]:
        uninstall()
    elif len(sys.argv) == 3 and sys.argv[1] == "install":
        install(Path(sys.argv[2]))
    else:
        raise SystemExit("Run the installer for your platform.")
