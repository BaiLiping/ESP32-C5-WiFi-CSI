# Empty-room CSI by Wi-Fi band

One ESP32-C5 recorded a fixed link in a room reported to be empty. The [manifest](manifest.csv) lists each run. Each CSV and HDF5 pair contains the same measurements, so count each pair once.

| Band and channel | Run | Window | Frames | Frames/s | Files |
| --- | --- | ---: | ---: | ---: | --- |
| [5 GHz · channel 44](5GHz/) | Second recording | 100 s | 3,562 | 35.62 | [HDF5](5GHz/empty%20room%205%20GHz.h5) · [CSV](5GHz/empty%20room%205%20GHz.csv) |
| [5 GHz · channel 44](5GHz/initial/) | Initial recording | 100 s | 3,185 | 31.85 | [HDF5](5GHz/initial/empty%20room%205%20GHz%20initial.h5) · [CSV](5GHz/initial/empty%20room%205%20GHz%20initial.csv) |
| [2.4 GHz · channel 11](2.4GHz/) | Receive-only attempt | 100 s | 0 | 0 | [Measurement log](2.4GHz/README.md) |

## Measurement

Both 5 GHz recordings used the primary channel centered at 5,220 MHz with a 20 MHz receiver bandwidth. The ESP32 received frames from its associated access point while sending small echo requests to the local gateway. Median RSSI was −55 dBm in both recordings. Frame intervals vary. Use the timestamps for time series analysis and keep the two runs separate.

Each complex value represents a frequency-domain channel estimate, H = I + jQ, measured from the legacy long training field (L-LTF). The ESP32 does not record continuous time-domain baseband samples. Packet-to-packet phase rotations are uncorrected. The [receiver documentation](../../ESP32-C5/README.md#what-is-measured) describes the measurement and its limits.

## Read the I/Q data

Run this example from this folder with Python, h5py and NumPy. It loads the second 5 GHz recording and checks the channel stored with each frame.

```python
import h5py
import numpy as np

with h5py.File("5GHz/empty room 5 GHz.h5", "r") as f:
    frames = f["frames"]
    assert f.attrs["band_ghz"] == 5
    assert np.all(frames["channel"][:] == 44)
    H = frames["csi_real"][:, 0, :] + 1j * frames["csi_imag"][:, 0, :]
    tones = f["subcarrier_index"][:]
    device_us = frames["device_us"][:]
    seconds = (device_us - device_us[0]) / 1e6

assert H.shape == (3562, 52)
assert np.isfinite(H).all()
assert tones.tolist() == [*range(-26, 0), *range(1, 27)]
```

HDF5 stores each component as a losslessly compressed float32 array with dimensions (frame, receiver, subcarrier). The values preserve the original signed 8-bit estimates. The initial recording retains its original HDF5 attributes. Use `frames/channel` to identify its band.

Each CSV row includes the channel, timestamps, radio metadata, the original 106 CSI bytes in `iq_raw_hex`, and the `I_k` and `Q_k` columns for k from −26 to −1 and +1 to +26. To decode the hex, read 53 signed byte pairs in Q, I order and omit the DC pair at zero-based index 26. Every active I/Q value in both 5 GHz recordings matches the original bytes. Neither frame sequence has gaps.
