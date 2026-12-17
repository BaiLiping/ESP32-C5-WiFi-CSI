# ESP32-C5 Wi-Fi CSI

Capture complex Wi-Fi channel estimates on an ESP32-C5 and inspect them in two local Ubuntu applications. The board sends measurements over USB. The laptop runs the dashboards, motion detector, and recording tools.

| Component | Purpose |
| --- | --- |
| [Receiver firmware](ESP32-C5/firmware/main/main.c) | Receive 20 MHz L-LTF estimates from the associated access point and stream checksummed frames over UART. |
| [CSI Monitor](ESP32-C5/) | View amplitude, phase, I/Q traces, the complex plane and RSSI. Record, replay and export CSV or HDF5. |
| [CSI Sensing](CSI-Sensing/) | Detect changes across 52 subcarriers, calibrate the quiet baseline and review guided motion tests. The live trigger is **4×** the calibrated level. |

The I/Q values represent the complex channel response for each subcarrier. They differ from time-domain samples taken by a software-defined radio. The motion detector identifies changes in the link. It cannot determine which object moved or establish that a room is empty.

## Sample recordings

The [5 GHz empty-room dataset](data/empty-room/) contains [two 100-second recordings](data/empty-room/5GHz/) from channel 44 (5,220 MHz). The ESP32-C5 used a **20 MHz receiver bandwidth** and recorded complex I/Q estimates for 52 subcarriers. The [manifest](data/empty-room/manifest.csv) lists the frame counts, timestamps and file paths for each run.

## Ubuntu setup

The host uses a graphical Ubuntu session with systemd user services, Python 3.12, uv or the Python venv module, Node.js 24 and npm. Live use also needs NetworkManager, iw, USB serial support, the acl and psmisc utilities, pkexec and a browser. The sensing launcher uses Google Chrome.

```bash
git clone https://github.com/BaiLiping/ESP32-C5-WiFi-CSI.git
cd ESP32-C5-WiFi-CSI
./setup.sh
```

Setup installs the host environment under `~/.local/share/esp32-c5`, builds both frontends, and installs two application launchers for the current user. Setup leaves the board untouched. The repository contains source, dependency locks and tests. The recorder saves new measurements locally in a Git-ignored folder. Network settings, hardware IDs, firmware images and backups also stay on the local machine.

## First use with a board

The hardware target is the [Waveshare ESP32-C5-WIFI6-KIT N32R8](https://docs.waveshare.com/ESP32-C5-WIFI6-KIT) with a 32 MiB flash chip, a CH343P bridge and a 2 MiB factory application partition at `0x10000`. The scripts expect that specific layout. Keep the antenna connected and use a data cable in the **UART** port next to BOOT.

1. Activate the [ESP-IDF](https://github.com/espressif/esp-idf/releases/tag/v6.1.1) 6.1.1 environment for the ESP32-C5. Run `cd ESP32-C5` and `./build.sh`.
2. Confirm which serial device belongs to the board. If needed, grant temporary access with `sudo setfacl -m "u:$USER:rw" /dev/ttyACM0`, substituting your confirmed port. Close any process using it.
3. Run `./backup-board.sh /dev/ttyACM0` once on a factory board. This reads the board identities, saves the full original flash locally, and verifies the backup. Keep a private copy of the entire `backup/` directory. If this board was previously paired, use its existing local backup instead.
4. To replace the factory demo, run `./flash.sh install`. This writes and verifies the receiver application. Read the [recovery instructions](ESP32-C5/README.md#maintenance) first.
5. Copy `receiver.example.json` to `receiver.local.json` and enter only your own active network name and wireless interface. Do not put a password in this file. For live use, the host requests the selected profile’s saved Wi-Fi key from NetworkManager and sends it in memory over the trusted USB cable to the paired board. The transfer uses no encryption on the cable. Use a trusted board and computer.

## Running the applications

From the repository root, run `./ESP32-C5/start.sh --open` for [CSI Monitor](http://127.0.0.1:8765/) or `./CSI-Sensing/start.sh --open` for [CSI Sensing](http://127.0.0.1:8766/). Both listen on loopback. The second command also starts the monitor if needed. Keep both services in the same checkout.

## Live viewing on bailiping.com

After local setup, run `./CSI-Sensing/start.sh --web` on the computer connected to the ESP32-C5. This starts both services and enables the read-only website endpoints for this checkout. If you upgraded while the old services were running, finish any recording or guided test before restarting those services.

Open [CSI Monitor](https://bailiping.com/csi-monitor/) or [CSI Sensing](https://bailiping.com/csi-sensing/) in Chrome on the same computer. Choose **Connect** and allow local network access if prompted. **Pause** freezes the display while the receiver continues. **Disconnect** stops the tab's requests. The usual idle timers still apply.

Website access is off by default. The opt-in file `ESP32-C5/.allow-web-live` stays local and persists across service restarts. Run `./CSI-Sensing/start.sh --no-web` to revoke access for both endpoints immediately. The desktop apps remain available.

While enabled, browser code from the origin `https://bailiping.com` can read current measurements from `/api/web-live` on loopback ports 8765 and 8766. Enable this only if you trust that origin. Requests can wake an idle receiver. The monitor supplies a rolling window of complex channel estimates and the sensor supplies its current detector output. The website endpoints exclude network credentials, device identifiers, saved files and controls. Visitors to the site connect to their own computer.

## Tests

These checks use synthetic data and can run without a board.

```bash
PY="$HOME/.local/share/esp32-c5/host-env/bin/python"
(cd ESP32-C5 && "$PY" -m unittest -v)
(cd CSI-Sensing && "$PY" -m unittest -v)
npm --prefix ESP32-C5/ui test
```

## References

The receiver uses the [Espressif router CSI method](https://github.com/espressif/esp-csi/tree/master/examples/get-started/csi_recv_router). The sensing algorithm draws on [ESPectre’s lightweight detector](https://github.com/francescopace/espectre/blob/main/docs/ALGORITHMS.md). HDF5 output follows the CSI array layout in [wifi_csi_sniffer](https://github.com/BaiLiping/wifi_csi_sniffer/blob/HEAD/src/io/frame_saving.cpp).
