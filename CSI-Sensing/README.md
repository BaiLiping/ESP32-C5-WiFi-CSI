# CSI Sensing

Launch **CSI Sensing** from Ubuntu, or run `./start.sh --open`. The [live display](http://127.0.0.1:8766/) processes data locally on the laptop. It reads the [CSI Monitor](http://127.0.0.1:8765/) measurement feed and shares that single receiver. The ESP32 firmware stays the same.

**Motion** means a sustained change in the measured channel. Movement near either antenna or along a reflection path can trigger an event. Radio interference and changing antenna position can also trigger it. A quiet reading cannot establish that the room is empty. This version does not identify people, objects, direction, or distance.

## Use

1. Place the board and antenna on a stable surface. Keep the laptop on the configured Wi-Fi network. Open the app and check for Streaming.
2. Choose **Calibrate** and stay still for 15 seconds. The first four seconds let you settle. The remaining interval measures a quiet baseline. If the new baseline is unstable, the app keeps the previous verified baseline for the same channel and board boot when available. Moving the board changes the link, so recalibrate after repositioning it.
3. Choose **Guided test** for a 44-second trial. Stay still, wave near the antenna only during each orange prompt, and stop promptly when it ends. The prompt intervals are 20–25 and 32–37 seconds. Leave the tab in view.
4. Open **Sessions** to review the timed chart or download JSON. Teal spans show wave prompts, peach shading shows detected events, and the dashed line is the threshold. Save live window stores up to two minutes of recent scores. The event count covers the current detector run, which can extend beyond the chart.
5. The event table uses approximate local clock times. A star indicates an event interrupted by a gap. The latest bar plot is per-tone relative amplitude spread. The center bin is blank.

Close the sensing pages to stop polling after 45 seconds. A test in progress finishes first. To stop only the sensing service, run `systemctl --user stop csi-sensing`. Reopen the launcher to start it again. The original CSI Monitor service handles its own idle timeout and UART access. Use both tools only on your own link with the knowledge of people in the area.

## Method

The design is informed by the [ESPectre lightweight detector](https://github.com/francescopace/espectre/blob/main/docs/ALGORITHMS.md). This is an independent statistical implementation for this board. It adapts the method to 52 measured L-LTF tones and uneven arrival times. No model weights or accuracy figures from other experiments are used.

For each packet the detector computes the magnitude of the complex estimate and divides it by that packet’s mean magnitude. This removes a common phase rotation and common amplitude scaling. It takes the median within 50 ms slots, then smooths five neighboring tones separately on each side of DC. Each one-second window needs 15 of 20 slots. A new score is computed every 200 ms.

For each tone compute the temporal interquartile range. The score before normalization is the root sum of the mean squared tone ranges and the squared temporal interquartile range of the spatial coefficient of variation. The bars show 100 times the individual tone ranges. The motion score divides the combined spread by the baseline threshold. It is a multiple of that threshold, not a probability.

The automatic startup threshold uses 2.8 times the 30th percentile of the first background estimates. A guided calibration uses the largest of 0.026, 2.7 times the median and the median plus six scaled median absolute deviations. An unstable baseline triggers a warning. A stored calibration is reused only when the channel and board clock origin match. Two successive scores at or above **4×** open an event. Three below **2.72×** close it. The calibrated baseline and the displayed score scale stay unchanged. Saved sessions use the trigger settings in effect when recorded. Missing measurements interrupt events. Delay between physical movement and the score depends on the window, radio traffic and event confirmation.

## Reading a guided test

The detector counts an event starting within a five-second cue or the following second as a match. Its quiet checks cover seconds 15–20, 27–32 and 39–44. The displayed delay is relative to the cue and includes reaction time. Movement outside a prompt and the one-second processing window can raise the quiet count. The checks overlap, so a single test cannot establish classification accuracy or a false-alarm rate.

## Files

- `sensing.py` implements signal processing, event detection and cue scoring.
- `app.py` is the loopback server and monitor client. It uses the receiver’s Python environment in `~/.local/share/esp32-c5/host-env`.
- `ui/` includes the React source and the production build. Rebuild with `npm --prefix ui run build`.
- `sessions/` contains local derived measurements, prompt times and events. A separate `calibration.json` contains the last accepted calibration. These are private. The sensing app does not receive Wi-Fi keys or packet contents.
- Run `~/.local/share/esp32-c5/host-env/bin/python -m unittest -v` in this folder for the numerical and calibration tests.
