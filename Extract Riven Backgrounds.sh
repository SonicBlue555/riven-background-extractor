#!/bin/sh
# Linux launcher: run from a terminal (./"Extract Riven Backgrounds.sh") or mark
# executable and use "Run as Program" in the file manager.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
    echo "Python 3 was not found. Install python3 (with python3-tk for the dialogs)."
    exit 1
fi
exec python3 extract_riven.py "$@"
