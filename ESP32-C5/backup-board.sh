#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
tool="$HOME/.local/share/esp32-c5/host-env/bin/esptool"
port="${1:-/dev/ttyACM0}"
[[ "$port" =~ ^/dev/ttyACM[0-9]+$ && -c "$port" ]] || { echo "Expected a UART device such as /dev/ttyACM0." >&2; exit 1; }
dev="/sys/class/tty/${port##*/}/device/.."
[[ $(cat "$dev/idVendor") == 1a86 && $(cat "$dev/idProduct") == 55d3 ]]
serial=$(cat "$dev/serial")
[[ -n "$serial" ]]
if fuser -s "$port"; then echo "Close the serial monitor first." >&2; exit 1; fi
mkdir -p backup
cd backup
if [[ -e factory-32MB.bin || -e SHA256SUMS ]]; then
    echo "An existing factory backup is protected. No changes made." >&2
    exit 1
fi
if [[ -e uart-id && $(cat uart-id) != "$serial" ]]; then
    echo "Local backup belongs to another USB adapter." >&2
    exit 1
fi
"$tool" --chip esp32c5 --port "$port" flash-id > identity.log 2>&1
grep -q 'Detected flash size: 32MB' identity.log || { echo 'Expected 32 MB flash.' >&2; exit 1; }
chip=$(awk '/^BASE MAC:/ {gsub(/:/,"",$NF);print tolower($NF)}' identity.log | sort -u)
[[ "$chip" =~ ^[0-9a-f]{12}$ ]] || { echo 'Cannot identify the board.' >&2; exit 1; }
if [[ -e board-id && $(cat board-id) != "$chip" ]]; then
    echo "The existing backup belongs to another board." >&2
    exit 1
fi
printf '%s\n' "$serial" > uart-id
printf '%s\n' "$chip" > board-id
for n in {0..7}; do
  addr=$((n * 4194304))
  if [[ ! -s chunk$n.bin ]]; then
    for baud in 2000000 1500000 921600; do
      date
      if "$tool" --chip esp32c5 -p "$port" -b "$baud" --after no-reset read-flash --flash-size 32MB "$addr" 0x400000 block.tmp > "chunk$n.log" 2>&1 && [[ $(stat -c %s block.tmp) = 4194304 ]]; then
          mv block.tmp "chunk$n.bin"
          break
      fi
      sleep 1
    done
  fi
  test "$(stat -c %s "chunk$n.bin")" = 4194304
  echo "Block $n saved"
done
cat chunk{0..7}.bin > flash.tmp
test "$(stat -c %s flash.tmp)" = 33554432
"$tool" --chip esp32c5 -p "$port" -b 921600 verify-flash --flash-size keep 0 flash.tmp > verify.log 2>&1
mv flash.tmp factory-32MB.bin
sha256sum factory-32MB.bin > SHA256SUMS
sha256sum -c SHA256SUMS
date
