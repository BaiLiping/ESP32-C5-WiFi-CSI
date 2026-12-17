"""Opt-in browser read access to two live views, separate from the desktop APIs."""
import json
from pathlib import Path
import re
import time

ORIGIN = 'https://bailiping.com'
ROUTE = '/api/web-live'
ENABLED = Path(__file__).resolve().with_name('.allow-web-live')


def monitor_view(capture, cursor):
    match = re.fullmatch(r'([0-9]{1,15}):([0-9]{1,10})', cursor)
    if not match:
        raise ValueError('invalid monitor cursor')
    snapshot = capture.snapshot(*map(int, match.groups()))
    # Exclude the port, errors, recording names and any future desktop-only fields.
    ready = snapshot['status'] == 'Streaming'
    return dict(online=ready, session=snapshot['session'], count=snapshot['count'],
                bad=snapshot['bad'], missed=snapshot['missed'], rejected=snapshot['rejected'],
                frames=[{k: row[k] for k in ('n','t','ch','r','iq')}
                        for row in snapshot['frames']] if ready else [])


def sensing_view(sensor, cursor):
    if cursor != 'sensing':
        raise ValueError('invalid sensing request')
    with sensor.lock:
        sensor.watch = time.monotonic()
        data = sensor.data()
        if not data['online']:
            return {'online': False}
        # Only the rolling detector window. Never expose archives, cue results,
        # wall-clock offsets, calibration files or messages from the receiver.
        out = {k: data[k] for k in ('online','now','channel','rate','state','score','tones',
                                    'motion_on','motion_off','unstable','calibrated')}
        out['points'] = [{'t': row['t'], 'score': row['score']} for row in data['points']]
        out['events'] = [{k: e[k] for k in ('start','end','peak','interrupted')}
                         for e in data['events'] if (e['end'] or data['now']) >= data['now'] - 120]
        return out


class WebLive:
    """Only GET /api/web-live with an explicit browser origin can wake a viewer."""

    def _viewer(self):
        return (self.path == ROUTE and self.client_address[0] == '127.0.0.1'
                and self.headers.get_all('Host') == [self.web_host]
                and self.headers.get_all('Origin') == [ORIGIN])

    def _web_headers(self, status):
        self.send_response(status)
        self.send_header('Access-Control-Allow-Origin', ORIGIN)
        self.send_header('Vary', 'Origin')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')

    def do_OPTIONS(self):
        if (not self._viewer() or self.headers.get('Access-Control-Request-Method') != 'GET'
                or self.headers.get('Access-Control-Request-Headers','').strip().lower() != 'x-csi-view'):
            return self.send_error(403)
        self._web_headers(204)
        self.send_header('Access-Control-Allow-Methods', 'GET')
        self.send_header('Access-Control-Allow-Headers', 'X-CSI-View')
        self.send_header('Access-Control-Max-Age', '300')
        self.end_headers()

    def web_get(self, snapshot, source):
        cursors = self.headers.get_all('X-CSI-View') or []
        if not self._viewer() or len(cursors) != 1:
            return self.send_error(403)
        if not ENABLED.is_file() or ENABLED.is_symlink():
            status, data = 403, b'{}'
        else:
            try:
                view = snapshot(source, cursors[0])
                status, data = 200, json.dumps(view, separators=(',', ':'), allow_nan=False).encode()
            except ValueError:
                status, data = 400, b'{}'
        self._web_headers(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass
