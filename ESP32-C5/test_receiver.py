"""Small deterministic tests for framing and the measured C5 L-LTF layout."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import zlib
from receiver import BINS, ReceiverError, parse_frame, send_profile
from monitor import Capture


def frame(invalid=0, size=106):
    raw = bytearray(range(size))
    raw[52:54]=bytes(2)
    raw[:2]=bytes([128,127])
    payload=b'@CSI,1,1000000,1234,-48,-95,44,3,%d,7,'%invalid+raw.hex().encode()
    return payload+b',%08x'%zlib.crc32(payload)


class ReceiverTests(unittest.TestCase):
    def test_wire_order_and_signedness(self):
        f = parse_frame(frame())
        iq = dict(zip(BINS,f.iq()))
        self.assertEqual(len(iq),52)
        self.assertNotIn(0,iq)
        self.assertEqual(iq[-26],[127,-128])
        self.assertEqual(iq[-1],[51,50])
        self.assertEqual(iq[1],[55,54])
        self.assertEqual(iq[26],[105,104])
    def test_mask(self):
        self.assertEqual(parse_frame(frame(1)).iq()[:3],[None,None,[5,4]])
    def test_crc_or_length(self):
        for x in (frame().replace(b'-48',b'-45'),frame(size=104),b'noise'):
            with self.assertRaises(ValueError):
                parse_frame(x)
    def test_history_cursor(self):
        c=Capture()
        c.accept(parse_frame(frame()))
        first=c.snapshot(-1,0)
        self.assertEqual(len(first['frames']),1)
        self.assertEqual(c.snapshot(first['session'],1)['frames'],[])
        self.assertEqual(len(c.snapshot(0,1)['frames']),1)
    def test_unconfigured_profile(self):
        from receiver import selected_network
        with TemporaryDirectory() as tmp:
            profile = Path(tmp) / 'receiver.local.json'
            with patch('receiver.PROFILE',profile):
                with self.assertRaises(ReceiverError):
                    selected_network()
                profile.write_text('{"ssid":"","interface":""}')
                with self.assertRaises(ReceiverError):
                    selected_network()
                profile.write_text('{"ssid":"own lab","interface":"wlan0"}')
                self.assertEqual(selected_network(),('own lab','wlan0'))

    def test_other_serial_port(self):
        with patch('receiver.paired_port',return_value='/dev/ttyACM0'),patch('receiver._command') as cmd:
            with self.assertRaises(ReceiverError):
                send_profile(type('Test',(),{'port':'/dev/ttyACM2'})(),'unpaired')
            cmd.assert_not_called()


if __name__ == '__main__':
    unittest.main()
