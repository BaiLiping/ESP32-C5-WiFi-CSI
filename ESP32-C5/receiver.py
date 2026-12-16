"""Private USB link for the paired C5 board. No credentials in arguments or logs."""
from __future__ import annotations

import dataclasses
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import time
import zlib

import serial
from serial.tools import list_ports

ROOT = Path(__file__).resolve().parent
PROFILE = ROOT / "receiver.local.json"
BAUD = 460800
# Measured on this C5, 8-bit L-LTF is centered. Pair 26 is the null DC bin.
BINS = (*range(-26, 0), *range(1, 27))


class ReceiverError(Exception):
    """Sanitized operator-facing message."""


def paired_port():
    try:
        expect = (ROOT / 'backup/uart-id').read_text().strip()
    except OSError:
        raise ReceiverError('Pair a board for live measurements. Recordings remain available.') from None
    if not expect:
        raise ReceiverError('The local UART identifier is missing.')
    for port in list_ports.comports():
        if (port.vid, port.pid, port.serial_number) == (0x1A86, 0x55D3, expect):
            if not os.access(port.device, os.R_OK | os.W_OK):
                raise ReceiverError('Serial access expired. Run ./start.sh again.')
            return port.device
    raise ReceiverError('Connect the paired ESP32-C5 to its UART port.')


def _command(*args):
    return subprocess.check_output(args, stderr=subprocess.DEVNULL, timeout=7).removesuffix(b'\n')


def selected_network():
    """Only an explicitly configured local profile can be sent to a paired board."""
    try:
        settings = json.loads(PROFILE.read_text(encoding="utf-8"))
        ssid = settings["ssid"]
        interface = settings["interface"]
        if not isinstance(ssid, str) or not 1 <= len(ssid.encode()) <= 32:
            raise ValueError
        if not isinstance(interface, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,14}", interface):
            raise ValueError
        return ssid, interface
    except (OSError, KeyError, TypeError, ValueError):
        raise ReceiverError("Configure your approved network in receiver.local.json.") from None


def send_profile(port, chip):
    # Only use this paired UART and the named active Wi-Fi connection. Never send
    # credentials in response to ordinary boot text or to a different device.
    if port.port != paired_port():
        raise ReceiverError('Receiver identity mismatch. No credentials sent.')
    try:
        expected = (ROOT / 'backup/board-id').read_text().strip()
    except OSError:
        raise ReceiverError('Complete local board pairing before connecting.') from None
    if not re.fullmatch('[0-9a-f]{12}', expected) or chip != expected:
        raise ReceiverError('Receiver identity mismatch. No credentials sent.')
    ssid, interface = selected_network()
    try:
        link = _command('iw', 'dev', interface, 'link')
        match = re.search(rb'Connected to ((?:[0-9a-f]{2}:){5}[0-9a-f]{2})', link, re.I)
        freq = re.search(rb'freq:\s*(\d+)', link)
        if not (match and freq and b'SSID: ' + ssid.encode() in [x.strip() for x in link.splitlines()]):
            raise ReceiverError('Join the configured Wi-Fi network on this laptop first.')
        mhz = int(freq[1])
        if 2412 <= mhz <= 2472:
            channel = (mhz - 2407) // 5
        elif 5180 <= mhz <= 5885:
            channel = (mhz - 5000) // 5
        else:
            raise ReceiverError('The laptop must use a supported 2.4 or 5 GHz channel.')
        uuid = _command('nmcli', '-g', 'GENERAL.CON-UUID', 'device', 'show', interface).decode()
        if _command('nmcli','-e','no','-g','802-11-wireless.ssid','connection','show','uuid',uuid) != ssid.encode():
            raise ReceiverError('The active Wi-Fi profile changed.')
        # Only the selected profile goes to the serial port, in process memory.
        # No shell, browser, file, log or command line ever receives the key.
        key = bytearray(_command('nmcli','-e','no','--show-secrets','-g',
                                '802-11-wireless-security.psk','connection','show','uuid',uuid))
    except (subprocess.SubprocessError, OSError, UnicodeError):
        raise ReceiverError('NetworkManager could not read the active profile.') from None
    packet = bytearray()
    try:
        if not 8 <= len(key) <= 64:
            raise ReceiverError('NetworkManager did not make the saved Wi-Fi key available.')
        ap = match[1].lower().replace(b':', b'')
        packet.extend(b'@JOIN,%d,%s,%s,' % (channel, ap, ssid.encode().hex().encode()))
        packet.extend(key.hex().encode())
        packet.extend(b'\n')
        port.write(packet)
        port.flush()
    finally:
        key[:] = b'\x00' * len(key)
        packet[:] = b'\x00' * len(packet)


@dataclasses.dataclass(slots=True)
class Frame:
    number: int
    device_us: int
    rx_us: int
    rssi: int
    noise: int
    channel: int
    phy: int
    invalid: int
    rx_seq: int
    raw: str

    def iq(self):
        # Espressif wire order is imaginary, real. Preserve raw bytes separately.
        signed = struct.unpack('106b', bytes.fromhex(self.raw))
        return [None if self.invalid and k < -24 else [signed[2*(k + 26)+1], signed[2*(k + 26)]] for k in BINS]


def parse_frame(line):
    payload, crc = line.rsplit(b',', 1)
    if len(crc) != 8 or zlib.crc32(payload) != int(crc, 16):
        raise ValueError('CRC mismatch')
    tag, *meta, raw = payload.split(b',')
    if tag != b'@CSI' or len(meta) != 9 or not re.fullmatch(rb'[0-9a-f]{212}',raw):
        raise ValueError('Invalid CSI frame length or encoding')
    f = Frame(*map(int, meta), raw.decode('ascii'))
    if (f.invalid not in (0, 1) or not -128 <= f.rssi <= 0 or not 1 <= f.channel <= 177
            or f.number < 1 or f.device_us < 0 or not 0 <= f.rx_us < 2**32):
        raise ValueError('Invalid metadata')
    return f


def run_link(update, accept, active):
    """One connection. Device reset, stream loss or idle closes the session."""
    device = paired_port()
    port = serial.Serial(baudrate=BAUD, timeout=0.25, write_timeout=2, exclusive=True)
    port.port, port.dtr, port.rts = device, False, False
    with port:
        update('Waiting for receiver', port=device)
        last_rx = time.monotonic()
        last_keep, sent, linked = 0, False, False
        bad, last_number, missed = 0, 0, 0
        try:
            while active():
                now = time.monotonic()
                if sent and now - last_keep > 3:
                    port.write(b'@KEEP\n')
                    last_keep = now
                if now - last_rx > (9 if linked else 25):
                    raise ReceiverError('No receiver response. Check UART and tap RESET.')
                packet = port.read_until(b'\n', 512).strip()
                if not packet:
                    continue
                if packet.startswith(b'@C5READY,1,') and not sent:
                    chip = packet.split(b',')[-1].decode('ascii', 'ignore')
                    send_profile(port, chip)
                    sent = True
                    update('Joining Wi-Fi', port=device)
                    last_rx = time.monotonic()
                elif sent and packet.startswith(b'@C5READY,1,') and now-last_rx > 2:
                    raise ReceiverError('Receiver restarted. Reconnecting…')
                elif sent and packet == b'@LINK':
                    linked = True
                    last_rx = time.monotonic()
                    update('Waiting for CSI')
                elif sent and packet.startswith(b'@ERR,'):
                    fields = packet.split(b',')
                    stage = re.sub('[^a-zA-Z0-9_]', '', fields[1].decode('ascii','ignore'))[:28]
                    code = fields[-1].decode('ascii','ignore')
                    raise ReceiverError(f'Receiver error at {stage} ({code if code.isnumeric() else "unknown"}).')
                elif linked and packet.startswith(b'@STAT,'):
                    try:
                        channel, rssi, received, rejected, overflow, replies = map(int, packet[6:].split(b','))
                    except ValueError:
                        continue
                    last_rx = time.monotonic()
                    update(None, channel=channel, station_rssi=rssi, received=received,
                           rejected=rejected, overflow=overflow, replies=replies, bad=bad, missed=missed)
                elif linked and packet.startswith(b'@CSI,'):
                    try:
                        f = parse_frame(packet)
                    except ValueError:
                        bad += 1
                        continue
                    last_rx = time.monotonic()
                    missed += max(0, f.number - last_number - 1)
                    last_number = f.number
                    accept(f)
        finally:
            if sent and port.is_open:
                try:
                    port.write(b'@STOP\n')
                    port.flush()
                except serial.SerialException:
                    pass
