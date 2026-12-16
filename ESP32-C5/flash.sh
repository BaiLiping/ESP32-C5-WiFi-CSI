#!/bin/bash
# This board has a 2 MiB factory application at 0x10000. Never write other regions.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
base="$HOME/.local/share/esp32-c5/host-env/bin"
case "${1-}" in
  install) app=firmware/build/csi_monitor.bin ;;
  restore) app=backup/factory-app.bin ;;
  *) echo "Usage: ./flash.sh install | restore"; exit 2 ;;
esac
(cd backup && sha256sum --check SHA256SUMS)
"$base/python" - <<'PY'
from pathlib import Path
import struct
d=Path('backup/factory-32MB.bin').read_bytes()
if len(d)!=0x2000000: raise SystemExit("Incorrect backup size.")
if not any(struct.unpack_from('<HBBII',d,i)==(0x50AA,0,0,0x10000,0x200000) for i in range(0x8000,0x9000,32)):
    raise SystemExit("Unsupported partition table.")
if d[0x10000]!=0xe9: raise SystemExit("Missing factory image header.")
Path('backup/factory-app.bin').write_bytes(d[0x10000:0x210000])
PY
[[ -s "$app" ]] || { echo "Missing application image. Build the firmware first." >&2; exit 1; }
if [[ $(stat -c %s "$app") -gt 2097152 ]]; then echo "Image exceeds the factory partition"; exit 1; fi
port=$("$base/python" -c 'from receiver import paired_port; print(paired_port())')
if fuser -s "$port"; then echo "Stop the monitor before writing firmware."; exit 1; fi
target=("$base/esptool" --chip esp32c5 --port "$port" --baud 921600)
actual=$("${target[@]}" read-mac | awk '/^BASE MAC:/ {gsub(/:/,"",$NF);print $NF}' | sort -u)
[[ "$actual" == "$(cat backup/board-id)" && -n "$actual" ]] || { echo "Board ID mismatch"; exit 1; }
"${target[@]}" --after no-reset write-flash 0x10000 "$app" >"backup/$1-write.log" 2>&1 || { tail -c 400 "backup/$1-write.log"; exit 1; }
"${target[@]}" verify-flash 0x10000 "$app" >"backup/$1-check.log" 2>&1 || { tail -c 400 "backup/$1-check.log"; exit 1; }
tail -c 208 "backup/$1-check.log"
