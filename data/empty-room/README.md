# Empty room

One ESP32-C5 recorded a fixed Wi-Fi link for 100 seconds in a room reported to be empty. The local motion detector flagged no motion during the recording. The two files contain the same 3,185 frames. Count them once when combining recordings.

| File | Contents |
| --- | --- |
| [empty room.h5](empty%20room.h5) | Complex CSI stored as separate real and imaginary arrays, subcarrier indices, timestamps and radio metadata |
| [empty room.csv](empty%20room.csv) | One row per frame, with signed I and Q columns, the original 106 CSI bytes in hex, timestamps and radio metadata |

## Measurement

The receiver measured the legacy long training field (L-LTF) on channel 44 (5,220 MHz) with a 20 MHz receiver bandwidth. It averaged 31.85 frames per second. Intervals vary, so use the recorded timestamps for time series analysis. Median RSSI was −55 dBm. All 52 active subcarriers have valid I/Q values in every frame, and the frame sequence has no gaps.

Each complex value represents a frequency-domain channel estimate, H = I + jQ. The ESP32 does not record continuous time-domain baseband samples. Packet-to-packet phase rotations are uncorrected. The [receiver documentation](../../ESP32-C5/README.md#what-is-measured) describes the measurement and its limits.

## Read the I/Q data

Run this example from this folder with Python, h5py and NumPy.

```python
import h5py
import numpy as np

with h5py.File("empty room.h5", "r") as f:
    frames = f["frames"]
    H = frames["csi_real"][:, 0, :] + 1j * frames["csi_imag"][:, 0, :]
    tones = f["subcarrier_index"][:]
    device_us = frames["device_us"][:]
    seconds = (device_us - device_us[0]) / 1e6

assert H.shape == (3185, 52)
assert np.isfinite(H).all()
assert tones.tolist() == [*range(-26, 0), *range(1, 27)]
```

HDF5 stores each component as a losslessly compressed float32 array with dimensions (frame, receiver, subcarrier). The values preserve the original signed 8-bit estimates. The CSV names each pair `I_k` and `Q_k`, where k runs from −26 to −1 and +1 to +26. To decode `iq_raw_hex`, read 53 signed byte pairs in Q, I order and omit the DC pair at zero-based index 26. All 331,240 active I and Q values were checked against the raw bytes in both formats.
