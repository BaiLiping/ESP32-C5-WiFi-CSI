# ESP32-C5 CSI Monitor

Run **CSI Monitor** from the Ubuntu applications menu or run `./start.sh --open` in this folder. The dashboard runs locally at [127.0.0.1 on port 8765](http://127.0.0.1:8765/).

See the [setup instructions](../README.md) for a new checkout. Use a USB data cable to the Waveshare **UART** port beside BOOT. Attach the external antenna before using Wi-Fi. The launcher can request local authorization for this serial device on each fresh plug. The temporary permission expires when unplugged. The monitor needs no sudo privileges.

## Using the monitor

- **Live** shows the last 1 to 60 seconds of channel estimates and received signal strength. Click the info icon for units. The most recent frame is at the right edge. Frame rate is computed over about three seconds.
- **Pause** freezes the displayed data. The receiver and any recording continue. **Resume** catches up to the live history.
- Click a row in the heatmap, then choose **I/Q**. You can also pick any active subcarrier there. I is blue, Q is orange. The complex plane shows recent estimates for that subcarrier, with the most recent point in orange. Try a two-second window to separate individual measurements.
- **Record** starts saving one row per accepted frame on Ubuntu. Select **Stop** before closing the page. **Recordings** supports timed playback, seeking and CSV or HDF5 downloads. The browser loads the selected replay into memory. For very long sessions, analyze the CSV offline.
- When the last viewer stops polling for 90 seconds, the service ends capture, closes the recording and resets the board. The local service stays available during this login. To stop it completely, run `systemctl --user stop esp32-csi-monitor`. Opening the app starts it again.

## What is measured

The C5 is a single receiver in station mode. It joins the access point currently serving the laptop on the authorized Wi-Fi profile and uses a 20 MHz channel. It sends small ICMP echo requests to its local gateway at a nominal 20 Hz, following the [Espressif router CSI example](https://github.com/espressif/esp-csi/tree/master/examples/get-started/csi_recv_router). Estimates also arrive for other received frames from that access point, so the frame rate varies. Only radio metadata and channel estimates leave the board. No payloads are exported.

Each estimate is the complex channel response H = I + jQ for the legacy long training field. The recorded I and Q values represent CSI. A USRP would additionally supply time-domain baseband waveform samples, which this monitor does not acquire. Amplitude is 20 log10 of the magnitude relative to one integer count. A zero magnitude is plotted at the heatmap floor. RSSI is separately measured in dBm. Phase is atan2(Q,I) in degrees and includes uncorrected packet-to-packet phase rotations. Absolute phase and range have not been calibrated.

The firmware explicitly requests 8-bit L-LTF for ESP-IDF 6.1.1. Each frame has 106 bytes, decoded as 53 signed imaginary/real pairs following the [ESP-IDF byte convention](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c5/api-guides/wifi-driver/wifi-vendor-features.html). See the [Espressif precision note](https://github.com/espressif/esp-idf/issues/18982) for the alternative packed format. The decoder assumes centered ordering from −26 through +26, skipping the DC bin at pair 26. Check the layout before using another chip or firmware version. The transfer retains the original byte string for independent verification. Invalid leading samples are masked when the receiver flags them. A CRC-32 check covers each serial record. Dropped counts are sequence gaps in the serial stream. They do not measure Wi-Fi packet loss.

## Files and privacy

- `monitor.py`, `receiver.py` and `ui/` run on Ubuntu. The local web service binds to loopback. Charts are drawn from real measurements. `firmware/` contains the ESP-IDF receiver.
- `recordings/` holds local CSV files. Each row has a UTC receipt timestamp, monotonic board microseconds, the 32-bit radio timestamp, signal metadata, original bytes and signed I/Q columns. Radio timestamps can wrap. Use Recordings to download an HDF5 copy.
- HDF5 uses the [wifi_csi_sniffer CSI array layout](https://github.com/BaiLiping/wifi_csi_sniffer/blob/HEAD/src/io/frame_saving.cpp) for `/frames/csi_real` and `/frames/csi_imag`, each shaped (frames, 1, 52). `/subcarrier_index` labels the last axis. `/frames/timestamp` contains host UTC microseconds. The ESP32 does not supply the USRP sample offsets or calibrated baseband power. Missing values are NaN.
- The receiver checks the paired USB adapter and board identifiers. NetworkManager provides only the chosen active profile. The host passes the saved key over the local USB cable at startup. The firmware uses volatile Wi-Fi storage, and the password is excluded from project files, recordings and browser traffic. The serial cable is a trusted local connection. The firmware stops when the host heartbeat ends.
- Keep the private `backup/` directory on this machine. It contains device identifiers and the original flash contents. The repository excludes these files.

## Maintenance

The user-local ESP-IDF and Python environments are in `~/.local/share/esp32-c5`. No development tools need to run during ordinary monitoring. Run `npm --prefix ui run build` to rebuild the frontend. Run `./build.sh` to compile the firmware. The current build is for this 32 MB Waveshare board. Test the decoder with `~/.local/share/esp32-c5/host-env/bin/python -m unittest -v` and the UI calculations with `npm --prefix ui test`.

The backup tool verifies the 32 MiB flash image against the device before installation. The flash tool writes only the application partition at 0x10000. To return to the original demo, close the viewer, stop the service with `systemctl --user stop esp32-csi-monitor` and run `./flash.sh restore` with the same authorized board attached. That command checks the backup hash and board ID before replacing the application. To reinstall the monitor firmware use `./flash.sh install`. Both commands write the board. The restore path has been checked offline only.
