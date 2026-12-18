"""Chrome and Edge native messaging host for Windows and macOS."""

import json
import os
import re
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import unicodedata
from pathlib import Path

ORIGIN = "chrome-extension://ccipkdlkapaceahimnpiejjjbiacocja/"
ROOT = Path(__file__).resolve().parent
PREF = ROOT / "download-path.txt"
WINDOWS = sys.platform == "win32"
BIN = (
    ROOT / "bin"
    if WINDOWS
    else (
        Path((ROOT / "brew-bin.txt").read_text(encoding="utf8"))
        if (ROOT / "brew-bin.txt").exists()
        else Path("/opt/homebrew/bin")
    )
)
SYSTEM = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
HIDDEN = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}
FORMATS = {"mp3": (128, 192, 320), "mp4": (360, 720, 1080, 2160)}


def tool(name):
    return BIN / (name + ".exe" if WINDOWS else name)


def default_folder():
    if WINDOWS:
        import winreg

        key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
                value = winreg.QueryValueEx(
                    handle, "{374DE290-123F-4565-9164-39C4925E467B}"
                )[0]
            path = Path(os.path.expandvars(value))
            if path.is_absolute():
                return path / "Nava"
        except OSError:
            pass
    return Path.home() / "Downloads" / "Nava"


def send(state, **data):
    raw = json.dumps(dict(state=state, **data), ensure_ascii=False).encode()
    sys.stdout.buffer.write(struct.pack("=I", len(raw)) + raw)
    sys.stdout.buffer.flush()


def receive():
    def exact(n):
        buf = b""
        while len(buf) < n:
            part = os.read(0, n - len(buf))
            if not part:
                raise EOFError
            buf += part
        return buf

    (n,) = struct.unpack("=I", exact(4))
    if not 2 <= n <= 4096:
        raise ValueError
    request = json.loads(exact(n))
    if not isinstance(request, dict):
        raise TypeError("Expected an object")
    return request


def destination():
    if not PREF.exists():
        return default_folder()
    folder = Path(PREF.read_text(encoding="utf-8"))
    if not folder.is_absolute():
        raise ValueError
    return folder


def save(path):
    if not path.is_absolute() or not path.is_dir():
        raise OSError
    with tempfile.NamedTemporaryFile(dir=path, prefix=".nava-probe-"):
        pass
    with tempfile.NamedTemporaryFile(
        dir=ROOT, delete=False, mode="w", encoding="utf-8"
    ) as temp:
        temp.write(str(path))
    os.replace(temp.name, PREF)


def choose():
    if WINDOWS:
        # Keep paths out of the command line. The dialog returns a UTF-8 path.
        script = r"""
$ErrorActionPreference = 'Stop'
$env:PSModulePath = (Join-Path $PSHOME 'Modules') + ';' + $env:PSModulePath
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Windows.Forms
[Windows.Forms.Application]::EnableVisualStyles()
$dialog = New-Object Windows.Forms.FolderBrowserDialog
$dialog.Description = 'نوا — انتخاب محل دانلود'
$dialog.ShowNewFolderButton = $true
if ($env:NAVA_CURRENT) { $dialog.SelectedPath = $env:NAVA_CURRENT }
try {
    if ($dialog.ShowDialog() -eq [Windows.Forms.DialogResult]::OK) {
        [Console]::Write($dialog.SelectedPath)
    }
} finally { $dialog.Dispose() }
"""
        result = subprocess.run(
            [
                str(SYSTEM / "WindowsPowerShell/v1.0/powershell.exe"),
                "-NoProfile",
                "-STA",
                "-Command",
                script,
            ],
            env={**os.environ, "NAVA_CURRENT": str(destination())},
            capture_output=True,
            check=True,
            **HIDDEN,
        )
        if result.stdout:
            save(Path(result.stdout.decode("utf-8-sig")))
        return
    script = """activate
try
    set picked to choose folder with prompt "نوا — محل دانلود را انتخاب کنید"
    return POSIX path of picked
on error number -128
    return ""
end try"""
    result = subprocess.run(
        ["/usr/bin/osascript", "-e", script], capture_output=True, check=True
    )
    value = result.stdout.decode("utf-8").removesuffix("\n")
    if value:
        save(Path(value))


def quality_args(fmt, quality):
    if fmt == "mp3":
        return [
            "-f",
            "ba[acodec!=unknown][audio_channels<=2]/ba/b",
            "-x",
            "--audio-format",
            "mp3",
            "--audio-quality",
            f"{quality}K",
        ]
    cap = f"[height<={quality}]"
    return [
        "-f",
        f"bv{cap}+ba[ext=m4a][audio_channels<=2]/bv{cap}+ba/b{cap}",
        "-S",
        "res,vcodec:h264,acodec:aac",
        "--merge-output-format",
        "mp4",
        "--remux-video",
        "mp4",
    ]


def arguments(vid, fmt, quality):
    if (
        not isinstance(vid, str)
        or not re.fullmatch("[A-Za-z0-9_-]{11}", vid)
        or not isinstance(fmt, str)
        or type(quality) is not int
        or quality not in FORMATS.get(fmt, ())
    ):
        raise ValueError
    return [
        str(tool("yt-dlp")),
        "--ignore-config",
        "--no-plugin-dirs",
        "--no-playlist",
        "--no-cache-dir",
        "--no-simulate",
        "--no-js-runtimes",
        "--js-runtimes",
        "deno:" + str(tool("deno")),
        "--ffmpeg-location",
        str(BIN),
        "--match-filter",
        "!is_live",
        "--socket-timeout",
        "22",
        "--retries",
        "3",
        "--fragment-retries",
        "3",
        "--abort-on-unavailable-fragments",
        "--encoding",
        "utf-8",
        "--newline",
        "--progress",
        "--progress-delta",
        "0.6",
        "--no-colors",
        "--progress-template",
        "download:BYTES:%(info.vcodec)s:%(progress.downloaded_bytes)s:%(progress.total_bytes)s:%(progress.total_bytes_estimate)s",
        "--progress-template",
        "postprocess:PROCESS",
        "--print",
        "before_dl:TITLE:%(title)j",
        "-o",
        "media.%(ext)s",
        *quality_args(fmt, quality),
        "--",
        "https://www.youtube.com/watch?v=" + vid,
    ]


def reason(log):
    log = log.lower()
    for code, keys in [
        ("login", ("sign in", "not a bot", "age-restricted")),
        ("video", ("private video", "unavailable", "removed")),
        ("format", ("requested format",)),
        ("denied", ("403", "429")),
        ("disk", ("permission denied", "no space", "operation not permitted")),
        ("network", ("connection", "timed out", "network", "unable to download")),
        ("convert", ("ffmpeg", "postprocessing")),
    ]:
        if any(word in log for word in keys):
            return code
    return "failed"


def publish(source, dest, title, vid, fmt):
    title = re.sub(
        r'[/\\:*?"<>|\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]', " ", title
    ).strip(" .")
    limit = min(180, 224 - len(str(dest))) if WINDOWS else 180
    if limit < 8:
        raise OSError("Path too long")
    title = (
        unicodedata.normalize("NFC", title)
        .encode()[:limit]
        .decode("utf8", "ignore")
        .strip()
        or "YouTube"
    )
    if WINDOWS and re.match(
        r"^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)", title, re.IGNORECASE
    ):
        title = "_" + title
    for i in range(1, 10001):
        suffix = "" if i == 1 else f" ({i})"
        target = dest / f"{title} [{vid}]{suffix}.{fmt}"
        try:
            target.touch(exist_ok=False)
        except FileExistsError:
            continue
        try:
            os.replace(source, target)
        except OSError:
            target.unlink(missing_ok=True)
            raise
        return target.name
    raise OSError


def progress(line):
    try:
        _, _, done, total, estimate = line.split(":")
        size = float(total if total != "NA" else estimate)
        percent = max(0, min(100, int(float(done) * 100 / size)))
    except (ValueError, ZeroDivisionError, OverflowError):
        percent = -1
    send(
        "download",
        track="audio" if line.startswith("BYTES:none:") else "video",
        percent=percent,
    )


def download(req, dest):
    vid, fmt, q = (req.get(k) for k in ("id", "format", "quality"))
    cmd = arguments(vid, fmt, q)
    if any(
        not os.access(tool(name), os.X_OK)
        for name in ["ffmpeg", "ffprobe", "yt-dlp", "deno"]
    ):
        return send("error", code="setup")
    if WINDOWS and len(str(dest)) > 216:
        return send("error", code="long")
    if not PREF.exists():
        dest.mkdir(parents=True, exist_ok=True)
    send("prepare")
    with tempfile.TemporaryDirectory(dir=dest, prefix=".nava-") as tmp:
        proc = subprocess.Popen(
            cmd,
            cwd=tmp,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf8",
            errors="replace",
            start_new_session=not WINDOWS,
            **HIDDEN,
        )
        stopped = threading.Event()

        def terminate():
            if proc.poll() is None:
                stopped.set()
                try:
                    if WINDOWS:
                        subprocess.run(
                            [
                                str(SYSTEM / "taskkill.exe"),
                                "/PID",
                                str(proc.pid),
                                "/T",
                                "/F",
                            ],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            check=False,
                            **HIDDEN,
                        )
                        if proc.poll() is None:
                            proc.kill()
                    else:
                        os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

        def watch():
            try:
                if receive().get("action") == "cancel":
                    terminate()
            except (EOFError, ValueError, TypeError, OSError):
                terminate()

        threading.Thread(target=watch, daemon=True).start()
        log, title = "", "YouTube"
        try:
            for line in proc.stdout:
                line = line.strip()
                if line.startswith("TITLE:"):
                    try:
                        val = json.loads(line[6:])
                        if isinstance(val, str):
                            title = val
                    except ValueError:
                        pass
                elif line.startswith("BYTES:"):
                    progress(line)
                elif line.startswith("PROCESS"):
                    send("convert")
                else:
                    log = (log + "\n" + line)[-16384:]
            status = proc.wait()
        finally:
            terminate()
            proc.wait()
        if stopped.is_set():
            return send("cancelled")
        if status:
            return send("error", code=reason(log))
        file = Path(tmp) / ("media." + fmt)
        if not file.is_file() or not file.stat().st_size:
            return send("error", code="empty")
        send("done", file=publish(file, dest, title, vid, fmt))


def main():
    if len(sys.argv) < 2 or sys.argv[1] != ORIGIN:
        return
    if WINDOWS:
        import msvcrt

        for fd in (0, 1):
            msvcrt.setmode(fd, os.O_BINARY)
        os.environ["PATH"] = os.pathsep.join(map(str, [BIN, SYSTEM, SYSTEM.parent]))
    else:
        os.umask(0o077)
        os.environ["PATH"] = str(BIN) + ":/usr/bin:/bin:/usr/sbin:/sbin"
    try:
        req = receive()
        action = req.get("action")
        if action in ("location", "reset", "choose"):
            if action == "choose":
                choose()
            if action == "reset":
                PREF.unlink(missing_ok=True)
            send("location", path=str(destination()), custom=PREF.exists())
        elif action == "folder":
            path = destination()
            if not PREF.exists():
                path.mkdir(parents=True, exist_ok=True)
            if not path.is_dir():
                raise OSError
            if WINDOWS:
                os.startfile(str(path), "open")
            else:
                subprocess.run(
                    ["/usr/bin/open", str(path)], check=True, stdout=subprocess.DEVNULL
                )
            send("opened")
        elif action == "download":
            download(req, destination())
        else:
            send("error", code="invalid")
    except (ValueError, TypeError, EOFError):
        send("error", code="invalid")
    except (OSError, subprocess.CalledProcessError):
        send("error", code="disk")


if __name__ == "__main__":
    main()
