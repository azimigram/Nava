# Nava for Chrome and Edge

Nava is a Persian-language extension for Chrome and Edge for downloading individual public YouTube videos you have permission to save. It uses the same Python native messaging host on Windows and macOS.

## Install

Download the project using **Code → Download ZIP**, then extract the whole archive. Run setup as the same user who runs your browser. Internet access is required for initial setup.

| Platform | Setup | Folder to load in your browser |
| --- | --- | --- |
| Windows 10 or 11, x64 | Double-click `install-windows.bat`. | `%LOCALAPPDATA%\NavaPython\extension` |
| macOS with [Homebrew](https://brew.sh/) | In the project directory, run `bash install-mac.command`. | `~/Library/Application Support/NavaPython/extension` |

Windows installs a private Python runtime and verifies the pinned downloads with SHA-256. The Mac script installs missing Homebrew tools. The macOS integration has been simulated but still needs verification on a real Mac.

1. Open `chrome://extensions/` or `edge://extensions/` and enable **Developer mode**. Remove older copies of Nava from that browser first.
2. Click **Load unpacked** and choose the installed folder above. On a Mac press **Command + Shift + G** to enter the path.
3. Pin Nava from the extensions menu. The local activation guide opens after setup and includes a button to copy the path.

## Use

Open a video and click Nava, or paste a YouTube link. Select MP4 for video with audio or MP3 for audio only. The MP4 limit is the maximum video height. Audio and video downloads may have separate progress indicators. Keep your browser running until the file is saved.

| Persian control | Action |
| --- | --- |
| تغییر پوشه | Choose where to save future downloads |
| پیش‌فرض | Restore the default Downloads/Nava folder |
| دانلودها | Open the current folder |
| لغو دانلود | Cancel the download |

Folder selection can close the popup. Reopen it to see the new destination. Live streams, protected content and videos requiring login are unsupported. The helper does not use browser cookies. It needs its own network access to YouTube.

## Update or remove

To update, finish active downloads, run the new setup script and reload Nava on each browser’s extensions page. To remove it, first remove the extension from each browser. Then run `uninstall-windows.bat` on Windows or `bash uninstall-mac.command` on macOS. Saved media and shared Homebrew packages are preserved.

[Developer notes](DEVELOPMENT.md) · [Persian documentation](../README.md) · Developed by [Aban Azimi](https://t.me/abanazimi)
