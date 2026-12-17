"""Exercise the browser boundary without a serial device or a network profile."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import monitor
from receiver import parse_frame
from test_receiver import frame
import web_live


class WebTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.flag = Path(tmp.name) / 'enabled'
        self.flag.touch()
        self.capture = monitor.Capture()
        self.capture.accept(parse_frame(frame()))
        self.capture.stats.update(recording='private.csv', port='secret')
        for change in (patch.object(web_live, 'ENABLED', self.flag),
                       patch.object(monitor, 'live', self.capture, create=True)):
            change.start()
            self.addCleanup(change.stop)
        self.server = ThreadingHTTPServer(('127.0.0.1',0), monitor.Handler)
        self.addCleanup(self.server.server_close)
        Thread(target=self.server.serve_forever, kwargs={'poll_interval':.02}, daemon=True).start()
        self.addCleanup(self.server.shutdown)

    def request(self, method='GET', path=web_live.ROUTE, **changes):
        h = {'Host':monitor.ADDRESS, 'Origin':web_live.ORIGIN, 'X-CSI-View':'0:0'}
        if method == 'OPTIONS':
            del h['X-CSI-View']
            h.update({'Access-Control-Request-Method':'GET', 'Access-Control-Request-Headers':'x-csi-view'})
        h.update(changes)
        conn = HTTPConnection(*self.server.server_address, timeout=2)
        try:
            conn.request(method, path, headers={k:v for k,v in h.items() if v is not None})
            r = conn.getresponse()
            return r.status, r.headers, r.read()
        finally:
            conn.close()

    def test_preflight(self):
        status, headers, _ = self.request('OPTIONS')
        self.assertEqual(status,204)
        self.assertEqual(headers['Access-Control-Allow-Origin'],web_live.ORIGIN)
        self.assertEqual(headers['Access-Control-Allow-Methods'],'GET')
        self.assertIsNone(self.capture.watched)
        for changes in [{'Origin':'null'}, {'Access-Control-Request-Method':'POST'},
                        {'Access-Control-Request-Headers':'x-csi-view, x-csi'}]:
            self.assertEqual(self.request('OPTIONS',**changes)[0],403)

    def test_never_widen_desktop_access(self):
        for changes in [{'Host':'example.org'}, {'Origin':None}, {'Origin':'null'},
                        {'Origin':web_live.ORIGIN+'.example.org'}, {'X-CSI-View':None}]:
            status, h, _ = self.request(**changes)
            self.assertEqual(status,403)
            self.assertNotIn('Access-Control-Allow-Origin',h)
        for method,path in [('POST','/api/record'), ('GET','/api/recordings'),
                            ('GET','/api/live'), ('OPTIONS','/api/live'), ('POST',web_live.ROUTE)]:
            status,h,_ = self.request(method,path,**{'X-CSI':'1'})
            self.assertEqual(status,403)
            self.assertNotIn('Access-Control-Allow-Origin',h)
        self.assertEqual(self.request(**{'X-CSI-View':'0:-1'})[0],400)
        self.flag.unlink()
        self.assertEqual(self.request()[0],403)
        self.assertIsNone(self.capture.watched)

    def test_incremental_read_only_snapshot(self):
        status, h, raw = self.request()
        self.assertEqual(status,200)
        self.assertEqual(h['Cache-Control'],'no-store')
        self.assertEqual(h['Access-Control-Allow-Origin'],web_live.ORIGIN)
        self.assertNotIn(b'private',raw)
        self.assertNotIn(b'secret',raw)
        data = json.loads(raw)
        self.assertEqual(len(data['frames'][0]['iq']),52)
        cursor = str(data['session'])+':1'
        self.assertFalse(json.loads(self.request(**{'X-CSI-View':cursor})[2])['frames'])
        self.capture.set_state('Connecting')
        self.assertFalse(json.loads(self.request()[2])['online'])

    def test_sensor_does_not_send_saved_or_old_data(self):
        from threading import Lock
        data = dict(online=True, now=200, channel=44, rate=26, state='Quiet', score=.12,
                    tones=[], motion_on=4, motion_off=2.72, unstable=False, calibrated=False,
                    result='private', offset=123456, points=[dict(score=.12,t=199,hidden=123)],
                    events=[dict(start=1,end=2),dict(start=199,end=None,peak=5,interrupted=False)])
        sensor = SimpleNamespace(lock=Lock(),data=lambda:data)
        out = web_live.sensing_view(sensor,'sensing')
        self.assertNotIn('result',out)
        self.assertNotIn('offset',out)
        self.assertEqual(out['points'],[{'score':.12,'t':199}])
        self.assertEqual(len(out['events']),1)
        data['online']=False
        self.assertEqual(web_live.sensing_view(sensor,'sensing'),{'online':False})
