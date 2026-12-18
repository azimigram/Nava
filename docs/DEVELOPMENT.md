# Development and dependencies

## Layout

| Path | Responsibility |
| --- | --- |
| `extension/` | Manifest V3 popup, URL parser, native port and session state |
| `host/nava.py` | Shared Python downloader, folder picker adapters and native message framing |
| `host/setup.py` | Install and remove files, verify downloads and register the helper for the current user in Chrome and Edge |
| `docs/Guide.html` | Local activation page copied beside the installed extension |
| `tests/` | Offline Python and JavaScript tests |

The Python code uses only the standard library. There is no npm build or pip environment. A Windows install uses embedded CPython. macOS uses the Python interpreter in the Homebrew prefix.

## Running tests

From the repository root, use Python 3.11 or newer and optionally Node.js 22 or newer for the JavaScript tests.

```sh
python3 -B -m unittest discover -s tests -v
node tests/extension.test.js
```

On Windows use `py -B -m unittest discover -s tests -v` for the first command. Tests use temporary directories, simulated browser events and a simulated macOS installation. They do not register a real browser host or contact YouTube.

For a release, test both setup and removal on each OS with a disposable user account. Verify that an authorized public sample produces an MP3 with an audio stream and an MP4 with both audio and video streams. Check cancel, Unicode destination paths, popup closure, repeated downloads, folder reset and retention of unrelated files during uninstall. Test a cold install as well as an upgrade.

## Browser integration

The extension uses `activeTab`, `storage` and `nativeMessaging`. Keep the manifest public key stable. Its SHA-256 prefix determines extension ID `ccipkdlkapaceahimnpiejjjbiacocja`. Changing the key also requires updating the origin in both Python modules. No private signing key is included.

Chrome and Edge start the helper via [Native Messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging). The native host name is `ir.nava.python_download`. On Windows the installer registers the host for the current user under both `Software\Google\Chrome\NativeMessagingHosts` and `Software\Microsoft\Edge\NativeMessagingHosts`. On macOS it writes per-user manifests under both Google/Chrome and Microsoft Edge in Application Support. See [Edge native messaging](https://learn.microsoft.com/en-us/microsoft-edge/extensions/developer-guide/native-messaging). The manifest allows only the Nava extension origin. The setup script checks message framing through the generated launcher before registration.

The helper accepts a video ID, a format and a quality from fixed allowlists. It assembles the YouTube URL locally and calls the downloader with an argument list. The native picker chooses the output directory. The browser cannot supply a destination path or custom command. Do not write logs to the native host's stdout. It is reserved for length-prefixed JSON.

## Runtime components

| Component | Windows source | macOS |
| --- | --- | --- |
| Python | [CPython 3.14.11 embeddable x64](https://www.python.org/downloads/release/python-31411/) | [Homebrew Python](https://formulae.brew.sh/formula/python) |
| yt-dlp | [2026.12.12 standalone executable](https://github.com/yt-dlp/yt-dlp/releases/tag/2026.12.12) | [Homebrew yt-dlp](https://formulae.brew.sh/formula/yt-dlp) |
| Deno | [2.9.9](https://github.com/denoland/deno/releases/tag/v2.9.9) | [Homebrew Deno](https://formulae.brew.sh/formula/deno) |
| FFmpeg and FFprobe | [Gyan 9.0.2 essentials](https://www.gyan.dev/ffmpeg/builds/) | [Homebrew FFmpeg](https://formulae.brew.sh/formula/ffmpeg) |

These runtime binaries are fetched at installation time. Each remains subject to its upstream license. Windows release URLs and hashes are in `host/setup.py`. The CPython URL and digest also appear in `install-windows.bat`. Update them together after independently verifying the new release. Review the [yt-dlp JavaScript runtime requirements](https://github.com/yt-dlp/yt-dlp/wiki/EJS) when changing the downloader. Re-running setup reuses matching installed files. If a pinned URL expires, update the version and digest together and publish a new release.

The original code is under [MIT](../LICENSE). The bundled [Vazirmatn](https://github.com/rastikerdar/vazirmatn) font is distributed under the [SIL Open Font License 1.1](../extension/OFL.txt). The preview images show sample data.

For Windows upgrades, also refresh the unpacked file hashes in `LOCAL_HASHES` when updating a release. A matching binary from the current install, the previous Nava installation or PATH can be copied locally. An unrecognized file is replaced from the pinned upstream archive before any version check is run.

## Publishing

Keep `README.md`, the four platform scripts, `host/`, `extension/`, `docs/` and `tests/` at the repository root. Include the license and Git dotfiles. No compiled program, local preferences, browser profile, downloaded media, tokens, cookies or private keys belong in the repository.
