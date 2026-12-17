# 2.4 GHz · channel 11

**No CSI samples were obtained in this run.** The ESP32-C5 confirmed channel 11 at 2,462 MHz with a 20 MHz receiver bandwidth. A 100-second receive-only window, restricted to the selected access point, produced zero CSI frames. The receiver reported zero rejected CSI records and zero queue overflows.

This result does not establish that the radio was off or that there was no motion. There are no I/Q values from this window to compare with the [5 GHz recordings](../5GHz/). The [manifest](../manifest.csv) marks the attempt as `no_frames` and leaves both data paths empty.
