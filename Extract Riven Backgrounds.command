#!/bin/sh
# macOS launcher: double-click (or drag a Riven ISO / extracted game folder onto it)
# to extract card backgrounds and build gallery.html.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
    echo "Python 3 was not found. Install it from https://www.python.org/downloads/"
    printf "Press Enter to close..."
    read _
    exit 1
fi
exec python3 run_riven.py "$@"
