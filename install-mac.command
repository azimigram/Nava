#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")"
if [[ "$(uname -s)" != Darwin || "$EUID" == 0 ]]; then
  echo "Run on macOS as your regular user, without sudo."
  exit 1
fi
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v brew >/dev/null; then
  echo "Please install Homebrew from https://brew.sh then run this script again."
  /usr/bin/open https://brew.sh
  exit 1
fi
prefix="$(brew --prefix)"
missing=()
for tool in python3 ffmpeg yt-dlp deno; do
  if [[ ! -x "$prefix/bin/$tool" ]]; then
    if [[ "$tool" == python3 ]]; then missing+=(python); else missing+=("$tool"); fi
  fi
done
if (( ${#missing[@]} )); then brew install "${missing[@]}"; fi
"$prefix/bin/python3" -I -B host/setup.py install "$prefix/bin"
echo 'Open chrome://extensions/ or edge://extensions/ and enable Developer mode.'
echo "Choose Load unpacked and select: $HOME/Library/Application Support/NavaPython/extension"
/usr/bin/open "$HOME/Library/Application Support/NavaPython/Guide.html"
