#!/bin/bash
# Install the two desktop launchers and host dependencies without touching hardware.
set -euo pipefail
cd "$(dirname "$0")"
base="$HOME/.local/share/esp32-c5"
mkdir -p "$base" "$HOME/.local/share/applications"
if command -v uv >/dev/null; then
    if [[ ! -x "$base/host-env/bin/python" ]]; then
        uv venv --python 3.12 "$base/host-env"
    fi
    uv pip install --python "$base/host-env/bin/python" -r ESP32-C5/requirements-host.txt
else
    if [[ ! -x "$base/host-env/bin/python" ]]; then
        python3.12 -m venv "$base/host-env"
    fi
    "$base/host-env/bin/python" -m pip install -r ESP32-C5/requirements-host.txt
fi
for app in ESP32-C5 CSI-Sensing; do
    npm --prefix "$app/ui" ci --no-fund --no-audit
    npm --prefix "$app/ui" run build
done
launcher() {
    local file="$HOME/.local/share/applications/$1.desktop"
    cat > "$file" <<DESKTOP
[Desktop Entry]
Type=Application
Name=$2
Exec="$PWD/$3/start.sh" --open
Icon=$PWD/$3/ui/public/icon.svg
Terminal=false
Categories=Science;DataVisualization;
DESKTOP
}
launcher esp32-csi-monitor 'CSI Monitor' ESP32-C5
launcher csi-sensing 'CSI Sensing' CSI-Sensing
echo 'Launch CSI Monitor or CSI Sensing from the applications menu.'
