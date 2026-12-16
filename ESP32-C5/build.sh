#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")/firmware"
export IDF_TARGET=esp32c5
if ! command -v idf.py >/dev/null; then
    base="$HOME/.local/share/esp32-c5"
    export PATH="$base/python-bin:/usr/bin:/bin:$HOME/.local/bin:$PATH"
    export IDF_TOOLS_PATH="${IDF_TOOLS_PATH:-$base/idf-tools}"
    if [[ ! -f "$base/esp-idf-v6.1.1/export.sh" ]]; then
        echo 'Activate the ESP-IDF 6.1.1 environment before running build.sh.' >&2
        exit 1
    fi
    . "$base/esp-idf-v6.1.1/export.sh" >/dev/null
fi
idf.py build
