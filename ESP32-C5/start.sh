#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
case ${1-} in
    --web) touch .allow-web-live ;;
    --no-web) rm -f -- .allow-web-live; echo "Website live access disabled."; exit 0 ;;
esac
base="$HOME/.local/share/esp32-c5/host-env/bin"
url="http://127.0.0.1:8765/"
# A temporary per-device ACL expires when the adapter is unplugged.
for tty in /sys/class/tty/ttyACM*; do
    [[ -s backup/uart-id ]] || break
    [[ -e "$tty/device/../serial" ]] || continue
    if [[ $(cat "$tty/device/../idVendor") == 1a86 && $(cat "$tty/device/../idProduct") == 55d3 &&
          $(cat "$tty/device/../serial") == "$(cat backup/uart-id)" ]]; then
        dev="/dev/${tty##*/}"
        if [[ ! -r "$dev" || ! -w "$dev" ]]; then
            pkexec /usr/bin/setfacl -m "u:$(id -un):rw" "$dev"
        fi
    fi
done
if ! systemctl --user is-active --quiet esp32-csi-monitor.service; then
    systemd-run --user --unit=esp32-csi-monitor --collect --working-directory="$PWD" \
      --property=UMask=0077 --property=LimitCORE=0 --property=NoNewPrivileges=yes \
      --setenv=PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/bin \
      "$base/python" "$PWD/monitor.py"
fi
echo "CSI Monitor on $url"
if [[ -f .allow-web-live ]]; then
    echo "Live viewing enabled for https://bailiping.com. Run ./start.sh --no-web to disable."
fi
if [[ ${1-} == --open ]]; then
    for _ in {1..25}; do
        if curl -fsS --noproxy '*' "$url" >/dev/null 2>&1; then exec xdg-open "$url"; fi
        sleep 0.2
    done
    echo "The monitor is unavailable." >&2
    exit 1
fi
