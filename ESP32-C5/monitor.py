"""Loopback-only CSI monitor. Serves the built app and numeric measurements."""
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import csv
import json
import mimetypes
import os
import re
import secrets
import signal
import threading
import time
from urllib.parse import urlsplit, parse_qs

import serial
import web_live

from receiver import BINS, ROOT, Frame, ReceiverError, run_link

PORT = 8765
ADDRESS = f'127.0.0.1:{PORT}'
ARCHIVE = ROOT / 'recordings'
WEB = ROOT / 'ui/dist'
FILENAME = re.compile(r'CSI_\d{8}_\d{6}_\d{6}Z\.csv')
HEADER = ['host_utc','frame','device_us','rx_us','rssi_dbm','noise_dbm','channel',
          'phy','first_word_invalid','rx_seq','iq_raw_hex',
          *(f'{axis}_{n}' for n in BINS for axis in ('I','Q'))]


def browser_frame(f, iq):
    return {'n':f.number, 't':f.device_us/1e6, 'r':f.rssi, 'ch':f.channel, 'iq':iq}


def replay(path):
    with path.open(newline='') as stream:
        for row in csv.DictReader(stream):
            f = Frame(*(int(row[key]) for key in HEADER[1:10]), row['iq_raw_hex'])
            yield browser_frame(f, f.iq())


class Capture:
    def __init__(self):
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.worker, daemon=True)
        self.watched = None
        self.output = None
        self.rows = 0
        # A restarted service must invalidate cursors in already-open views.
        self.session = secrets.randbits(40) + 1
        self.history = deque(maxlen=9600)
        self.set_state('Ready')

    def set_state(self, message):
        with self.lock:
            self.session += 1
            self.history.clear()
            self.last_csi = 0
            self.stats = dict(status=message, session=self.session, count=0, port=None,
                              bad=0, missed=0, rejected=0, overflow=0, replies=0)

    def update(self, message, **stats):
        with self.lock:
            if message:
                self.stats['status'] = message
            self.stats.update(stats)

    def active(self):
        return not self.stop.is_set() and self.watched is not None and time.monotonic() - self.watched < 90

    def worker(self):
        while not self.stop.is_set():
            if not self.active():
                if self.stats['status'] != 'Ready':
                    self.finish()
                    self.set_state('Ready')
                self.stop.wait(.25)
                continue
            self.set_state('Connecting')
            try:
                run_link(self.update, self.accept, self.active)
            except ReceiverError as exc:
                self.update(str(exc))
            except (serial.SerialException, OSError):
                self.update('UART disconnected. Check the cable and serial access.')
            finally:
                self.finish()
            if self.active():
                self.stop.wait(4)

    def accept(self, f):
        stamp = datetime.now(timezone.utc)
        iq = f.iq()
        with self.lock:
            self.last_csi = time.monotonic()
            self.stats['count'] += 1
            self.stats.update(status='Streaming', channel=f.channel)
            self.history.append(browser_frame(f, iq))
            while self.history and self.history[0]['t'] < f.device_us / 1e6 - 62:
                self.history.popleft()
            if self.output:
                try:
                    self.csv.writerow([stamp.isoformat(), f.number, f.device_us, f.rx_us, f.rssi,
                        f.noise, f.channel, f.phy, f.invalid, f.rx_seq, f.raw,
                        *(v for pair in iq for v in (pair or ('','')))])
                    self.rows += 1
                    if self.rows % 16 == 0:
                        self.output.flush()
                except OSError:
                    self.stats['error'] = 'Recording stopped. Check storage space.'
                    self.finish()

    def start(self):
        with self.lock:
            if self.output or time.monotonic() - self.last_csi > 2:
                return False
            name = datetime.now(timezone.utc).strftime('CSI_%Y%m%d_%H%M%S_%fZ.csv')
            self.output = (ARCHIVE / name).open('x', newline='')
            self.csv = csv.writer(self.output)
            self.csv.writerow(HEADER)
            self.rows = 0
            self.stats.pop('error', None)
            self.stats['recording'] = name
            return True

    def finish(self):
        with self.lock:
            if self.output:
                path = self.output.name
                try:
                    self.output.close()
                    if self.rows == 0:
                        os.unlink(path)
                except OSError:
                    self.stats['error'] = 'Unable to save the complete recording.'
                self.output = None
                self.stats.pop('recording', None)
                self.rows = 0

    def snapshot(self, session, after):
        with self.lock:
            self.watched = time.monotonic()
            status = self.stats.copy()
            if status['status'] == 'Streaming' and self.watched - self.last_csi > 2:
                status['status'] = 'Waiting for CSI'
            if session != self.session:
                after = 0
            batch = []
            for frame in reversed(self.history):
                if frame['n'] <= after:
                    break
                batch.append(frame)
            return dict(**status, frames=batch[::-1], rows=self.rows)


class Handler(web_live.WebLive, BaseHTTPRequestHandler):
    web_host = ADDRESS

    def log_message(self, *args):
        pass

    def respond(self, obj, code=200, mime=None, name=None):
        data = obj if mime else json.dumps(obj, separators=(',',':'), allow_nan=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', mime or 'application/json')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        if name:
            self.send_header('Content-Disposition', 'attachment; filename="'+name+'"')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def allowed(self, api):
        return (self.headers.get('Host') == ADDRESS and
                self.headers.get('Origin', 'http://' + ADDRESS) == 'http://' + ADDRESS and
                (not api or self.headers.get('X-CSI') == '1'))

    def do_GET(self):
        if self.path == web_live.ROUTE:
            return self.web_get(web_live.monitor_view, live)
        url = urlsplit(self.path)
        api = url.path.startswith('/api/')
        if not self.allowed(api):
            return self.respond({}, 403)
        if not api:
            name = 'index.html' if url.path == '/' else url.path[1:]
            if not re.fullmatch(r'index\.html|assets/[a-zA-Z0-9._-]+|icon\.svg', name):
                return self.respond({}, 404)
            path = WEB / name
            if not path.is_file() or path.is_symlink():
                return self.respond({}, 404)
            return self.respond(path.read_bytes(), mime=mimetypes.guess_type(name)[0] or 'application/octet-stream')
        q = parse_qs(url.query)
        try:
            if url.path == '/api/live':
                return self.respond(live.snapshot(int(q.get('session',['-1'])[0]),int(q.get('after',['0'])[0])))
            if url.path == '/api/recordings':
                return self.respond([{'name':p.name, 'bytes':p.stat().st_size, 'start':p.name[4:-4]}
                    for p in sorted(ARCHIVE.glob('CSI_*.csv'),reverse=True)
                    if FILENAME.fullmatch(p.name) and not p.is_symlink() and p.name != live.stats.get('recording')])
            name = q.get('name',[''])[0]
            if FILENAME.fullmatch(name) and name != live.stats.get('recording'):
                path = ARCHIVE / name
                if path.is_file() and not path.is_symlink():
                    if url.path == '/api/csv':
                        return self.respond(path.read_bytes(), mime='text/csv', name=name)
                    if url.path == '/api/h5':
                        from export_h5 import as_bytes
                        return self.respond(as_bytes(path), mime='application/x-hdf5', name=path.stem+'.h5')
                    if url.path == '/api/replay':
                        return self.respond(list(replay(path)))
        except (ValueError, KeyError, TypeError, OSError):
            return self.respond({}, 400)
        return self.respond({}, 404)

    def do_POST(self):
        if not self.allowed(True):
            return self.respond({}, 403)
        if self.path == '/api/record':
            try:
                if not live.start():
                    return self.respond({}, 409)
            except OSError:
                return self.respond({}, 507)
        elif self.path == '/api/stop':
            live.finish()
        else:
            return self.respond({}, 404)
        return self.respond({'recording':live.stats.get('recording')})


if __name__ == '__main__':
    os.umask(0o077)
    ARCHIVE.mkdir(exist_ok=True, mode=0o700)
    live = Capture()
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    live.thread.start()
    def shutdown(*_):
        live.stop.set()
        threading.Thread(target=server.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    print(f'CSI Monitor on http://{ADDRESS}/', flush=True)
    try:
        server.serve_forever()
    finally:
        live.stop.set()
        live.thread.join(timeout=5)
        live.finish()
        server.server_close()
