#!/bin/bash
# Double-click this file on macOS to start Media Downloader.
# The first run sets everything up (takes a minute); later runs start at once.
cd "$(dirname "$0")" || exit 1

PY=""
for candidate in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PY="$candidate"
    break
  fi
done

if [ -z "$PY" ]; then
  echo "Python 3.10 or newer is needed and wasn't found."
  echo "Install it from https://www.python.org/downloads/ (or: brew install python)"
  echo "then double-click start.command again."
  read -r -p "Press Return to close."
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "First run: setting things up..."
  "$PY" -m venv .venv || { read -r -p "Setup failed. Press Return to close."; exit 1; }
fi

echo "Checking for updates to the download engine..."
.venv/bin/python -m pip install --quiet --upgrade pip
if ! .venv/bin/python -m pip install --quiet --upgrade -r requirements.txt; then
  if ! .venv/bin/python -c 'import yt_dlp' 2>/dev/null; then
    echo "Couldn't install the required packages. Check your internet connection."
    read -r -p "Press Return to close."
    exit 1
  fi
  echo "(Couldn't check for updates - starting with the installed version.)"
fi

export PATH="$PWD/.venv/bin:$PATH"
exec .venv/bin/python app.py
