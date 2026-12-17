"""Local motion sensor. The existing Ubuntu receiver owns the serial port."""
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import sys
import threading
import time
import urllib.request

from sensing import CUES, Features, HISTORY, MOTION_ON, MOTION_OFF, Trigger, estimate, evaluate

ROOT=Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'ESP32-C5'))
import web_live

SAVED=ROOT/'sessions'
CALIBRATION=ROOT/'calibration.json'
ADDRESS='127.0.0.1:8766'
SOURCE='http://127.0.0.1:8765/api/live'
OPEN=urllib.request.build_opener(urllib.request.ProxyHandler({}))
NAME=re.compile(r'(trial|window)_\d{8}_\d{6}_\d{6}Z\.json')
def fetch(session,after):
    req=urllib.request.Request(f'{SOURCE}?session={session}&after={after}',headers={'X-CSI':'1'})
    with OPEN.open(req,timeout=3) as r:
        return json.load(r)

def stamp():
    return datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%fZ')

class Sensor:
    def __init__(self):
        self.lock=threading.RLock()
        self.watch=0.
        self.last_packet=0.
        self.source='Connecting'
        self.session=-1
        self.mode=None
        self.notice=''
        self.result=None
        self.reset(-1,None)

    def reset(self,sid,ch):
        if self.mode:
            self.notice='The test stopped because the source changed. Please start again.'
        self.session,self.ch=sid,ch
        self.mode=None
        self.after=0
        self.now=0
        self.origin=None
        self.features=Features()
        self.recent=deque()
        self.result=None
        self.clear()
        self.wall_offset=0.
        self.last_packet=0.

    def clear(self):
        self.floor=None
        self.uncertain=False
        self.baseline=[]
        self.rows=deque(maxlen=HISTORY*5+5)
        self.trigger=Trigger()
        self.last_check=None
        self.tones=[]
        self.calibrated=False

    def recall(self):
        # A board reboot changes the origin of its monotonic clock. Never
        # transfer calibration across channels or across receiver boots.
        try:
            d=json.loads(CALIBRATION.read_text())
            if d['channel']!=self.ch or abs(d['clock']-self.wall_offset)>2 or d['origin']>self.now:
                return False
            level,unstable=estimate(d['levels'], True)
            if unstable or not (0 < level < 10) or abs(level-d['threshold'])>1e-8:
                return False
        except (ValueError,TypeError,KeyError,OSError):
            return False
        self.floor=level
        self.uncertain=False
        self.calibrated=True
        return True

    def remember(self):
        record=dict(channel=self.ch,clock=self.wall_offset,origin=self.origin,
                    threshold=self.floor,levels=self.baseline)
        tmp=CALIBRATION.with_suffix('.tmp')
        tmp.write_text(json.dumps(record,allow_nan=False))
        tmp.replace(CALIBRATION)

    def begin(self,mode):
        if self.mode or not self.healthy():
            return False
        self.clear()
        self.mode=mode
        self.result=None
        self.origin=self.now
        self.notice=''
        return True

    def healthy(self):
        return self.source=='Streaming' and time.monotonic()-self.last_packet<1.6 and self.now>0

    def gap(self,why):
        self.notice=why
        self.mode=None
        self.result=None
        self.clear()
        self.features=Features()
        self.origin=None

    def ingest(self,batch):
        sid=batch['session']
        self.source=batch['status']
        if sid!=self.session:
            self.reset(sid,batch.get('channel'))
        frames=batch['frames']
        if not frames:
            if self.mode and not self.healthy():
                self.gap('Stream interrupted. Please repeat the test.')
            return
        wall=time.time()-frames[-1]['t']
        self.wall_offset=wall if not self.wall_offset else min(wall,self.wall_offset)
        for f in frames:
            t=f['t']
            if f['n']<=self.after:
                continue
            if self.now and (t<self.now or t-self.now>=1 or self.ch!=f['ch']):
                self.gap('Link changed. Calibrating again.')
                self.recent.clear()
            self.last_packet=time.monotonic()
            self.after=f['n']
            self.ch=f['ch']
            self.now=t
            self.recent.append(t)
            while self.recent and self.recent[0]<t-3:
                self.recent.popleft()
            if self.origin is None:
                self.origin=t
                if not self.mode and self.recall():
                    self.notice='Last stable calibration restored for this link.'
            item=self.features.push(t,f['iq'])
            if item is not None:
                self.on_check(*item)

    def on_check(self,t,z,tones,slots):
        elapsed=t-self.origin
        if self.last_check is not None and t-self.last_check>.6:
            self.trigger.stop(self.last_check,True)
        self.last_check=t
        if self.floor is None:
            manual=self.mode is not None
            if z is not None and elapsed>=(5 if manual else 1):
                self.baseline.append(z)
            if elapsed<(15 if manual else 12):
                return
            if len(self.baseline)<(40 if manual else 20):
                if manual:
                    self.gap('Too many missing CSI samples. Please retry.')
                return
            self.floor,self.uncertain=estimate(self.baseline,manual)
            self.calibrated=manual
            if manual and not self.uncertain:
                self.remember()
            if self.mode=='calibrate':
                self.mode=None
                if self.uncertain and self.recall():
                    self.notice='The new baseline was noisy. Kept the last stable calibration.'
                elif self.uncertain:
                    self.notice='Calibration was unstable. Please repeat while still.'
                else:
                    self.notice='Calibration complete.'
            elif not manual:
                self.notice=''
        score=z/self.floor if z is not None else None
        self.trigger.step(t,score)
        self.tones=[round(float(v)*100,3) for v in tones] if tones is not None else []
        self.rows.append(dict(t=round(t,5),value=round(z,7) if z is not None else None,
                              score=round(score,4) if score is not None else None, motion=self.trigger.open is not None,
                              slots=slots,tones=self.tones))
        if self.mode=='trial' and elapsed>=44:
            self.mode=None
            summary=self.data(archive=True)
            relative=[dict(x,t=round(x['t']-self.origin,5)) for x in self.rows]
            markers=[dict(e,start=e['start']-self.origin,confirmed=e['confirmed']-self.origin) for e in self.trigger.events]
            stats=evaluate(relative,markers)
            stats['valid']=stats['valid'] and not self.uncertain
            self.result=stats
            summary.update(result=stats,trial=True,cues=CUES)
            self.save(summary,'trial')
            if self.uncertain and self.recall():
                self.rows.clear()
                self.tones=[]
                self.trigger=Trigger()
                self.notice='Noisy test baseline. Restored the last stable calibration.'

    def save(self,obj,kind):
        name=kind+'_'+stamp()+'.json'
        obj.update(name=name,saved_utc=datetime.now(timezone.utc).isoformat())
        path=SAVED/name
        tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps(obj,separators=(',',':'),allow_nan=False))
        tmp.replace(path)
        return name

    def data(self,archive=False):
        online=self.healthy()
        if not online: status='Offline'
        elif not self.floor: status='Calibrating'
        elif not self.rows or self.rows[-1]['score'] is None or self.now-self.last_check>.6: status='Low data'
        elif self.trigger.open: status='Motion'
        else: status='Quiet'
        score=self.rows[-1]['score'] if self.rows and status in ['Motion','Quiet'] else None
        rate=(len(self.recent)-1)/max(.1,self.now-self.recent[0]) if len(self.recent)>1 and online else None
        pts=list(self.rows) if archive else [{k:v for k,v in row.items() if k!='tones'} for row in self.rows]
        return dict(now=self.now,offset=self.wall_offset,origin=self.origin,channel=self.ch,online=online,
                    source=self.source,score=score,rate=round(rate,1) if rate else None,count=self.trigger.total,
                    state=status,points=pts,tones=self.tones if score is not None else [],
                    events=list(self.trigger.events),mode=self.mode,notice=self.notice,result=self.result,
                    motion_on=MOTION_ON, motion_off=MOTION_OFF,
                    threshold=self.floor,unstable=self.uncertain,calibrated=self.calibrated,
                    elapsed=max(0,self.now-(self.origin or self.now)),cues=CUES)

    def run(self):
        while True:
            if self.mode is None and time.monotonic()-self.watch>45:
                time.sleep(.25)
                continue
            try:
                batch=fetch(self.session,self.after)
                with self.lock:
                    self.ingest(batch)
                time.sleep(.09)
            except (OSError,ValueError,KeyError,TypeError) as err:
                with self.lock:
                    self.source='Monitor unavailable'
                    if self.mode:
                        self.gap('The monitor stopped. Check the UART connection and try again.')
                print('Source issue',type(err).__name__,flush=True)
                time.sleep(1)

class Handler(web_live.WebLive, BaseHTTPRequestHandler):
    web_host = ADDRESS

    def log_message(self,*args):pass

    def allowed(self):
        return (self.headers.get('Host')==ADDRESS and self.headers.get('Origin','http://'+ADDRESS)=='http://'+ADDRESS
                and (not self.path.startswith('/api') or self.headers.get('X-Sensing')=='1'))

    def reply(self,obj,code=200,mime=None):
        data=obj if mime else json.dumps(obj,separators=(',',':'),allow_nan=False).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime or 'application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        try:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):pass

    def do_GET(self):
        if self.path == web_live.ROUTE:
            return self.web_get(web_live.sensing_view, sensor)
        if not self.allowed():return self.reply({},403)
        p=self.path.split('?')[0]
        if p=='/api/live':
            with sensor.lock:
                sensor.watch=time.monotonic()
                data=sensor.data()
            return self.reply(data)
        if p=='/api/sessions':
            names=[a.name for a in SAVED.iterdir() if NAME.fullmatch(a.name) and not a.is_symlink()]
            return self.reply(sorted(names,key=lambda n:n.split('_',1)[1],reverse=True))
        if p.startswith('/api/session/'):
            name=p[13:]
            if NAME.fullmatch(name) and (SAVED/name).is_file() and not (SAVED/name).is_symlink():
                return self.reply((SAVED/name).read_bytes(),mime='application/json')
        path='index.html' if p=='/' else p[1:]
        if re.fullmatch(r'index\.html|icon\.svg|assets/[A-Za-z0-9._-]+',path):
            f=ROOT/'ui/dist'/path
            if f.is_file() and not f.is_symlink():
                return self.reply(f.read_bytes(),mime=mimetypes.guess_type(path)[0] or 'application/octet-stream')
        self.reply({},404)

    def do_POST(self):
        if not self.allowed():return self.reply({},403)
        with sensor.lock:
            if self.path=='/api/save' and sensor.rows and not sensor.mode:
                return self.reply({'saved':sensor.save(sensor.data(True),'window')})
            if self.path=='/api/cancel' and sensor.mode:
                sensor.gap('Test canceled. Rebuilding the baseline.')
                return self.reply({})
            if self.path=='/api/dismiss':
                sensor.result=None
                sensor.notice=''
                return self.reply({})
            if self.path in ('/api/trial','/api/calibrate'):
                if sensor.begin(self.path.split('/')[-1]):return self.reply({})
        self.reply({},409)

if __name__=='__main__':
    os.umask(0o077)
    SAVED.mkdir(exist_ok=True,mode=0o700)
    sensor=Sensor()
    server=ThreadingHTTPServer(('127.0.0.1',8766),Handler)
    threading.Thread(target=sensor.run,daemon=True).start()
    server.serve_forever()
