#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
case ${1-} in
   --web) ../ESP32-C5/start.sh --web ;;
   --no-web) exec ../ESP32-C5/start.sh --no-web ;;
   *) ../ESP32-C5/start.sh > /dev/null ;;
esac
if ! systemctl --user is-active --quiet csi-sensing.service; then
   systemd-run --user --unit=csi-sensing --collect --working-directory="$PWD" \
      --property=UMask=0077 --property=LimitCORE=0 --property=NoNewPrivileges=yes \
      "$HOME/.local/share/esp32-c5/host-env/bin/python" "$PWD/app.py"
fi
url="http://127.0.0.1:8766/"
echo "CSI Sensing on $url"
if [[ ${1-} == --open ]]; then
 for _ in {1..25}; do
   if curl -fsS --noproxy '*' "$url" >/dev/null 2>&1; then exec google-chrome "$url"; fi
   sleep .2
 done
 exit 1
fi
