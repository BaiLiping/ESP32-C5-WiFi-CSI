"""One-link motion sensing on the host. Uses only per-tone channel estimates."""
from collections import deque
import math
import numpy as np

SLOTS = 20
STRIDE = 4
HISTORY = 120
MIN_VALID = 15
MOTION_ON = 4.0
MOTION_OFF = 0.68 * MOTION_ON
TONES = [*range(-26,0), *range(1,27)]
CUES = [
    (0,4,'ready','Get ready','Leave the antenna and board in place.'),
    (4,15,'calibrate','Stay still','Measuring the background for this link.'),
    (15,20,'quiet','Keep still','Quiet check before the first movement.'),
    (20,25,'wave','Wave your hand','Move back and forth 20–50 cm from the antenna.'),
    (25,32,'quiet','Stay still','Keep your hands still until the next cue.'),
    (32,37,'wave','Wave again','Repeat the same movement near the antenna.'),
    (37,44,'quiet','Stay still','Last quiet check. Keep the antenna in place.')
]
QUIET = [(15,20),(27,32),(39,44)]
WAVES = [(20,25),(32,37)]

def normalize(iq):
    """Suppress common gain and arbitrary phase while keeping the channel shape."""
    if len(iq) != 52:
        return None
    h = np.asarray([pair if pair is not None else (np.nan,np.nan) for pair in iq],float)
    if h.shape != (52,2):
        return None
    a = np.hypot(h[:,0],h[:,1])
    if np.isfinite(a).sum()<50 or np.nanmean(a)<1:
        return None
    return a / np.nanmean(a)


def measure(values):
    """Robust one-second multi-tone spread with a spatial turbulence term."""
    # Adjacent-tone averaging is confined to each side of the DC gap.
    block=np.asarray(values).reshape(-1,2,26)
    padded=np.pad(block,((0,0),(0,0),(2,2)),mode='edge')
    groups=np.lib.stride_tricks.sliding_window_view(padded,5,axis=-1)
    count=np.isfinite(groups).sum(axis=-1)
    smooth=(np.nansum(groups,axis=-1)/np.maximum(count,1)).reshape(-1,52)
    # A missing edge bin still has useful neighbors, but missing inputs never
    # become zero-amplitude measurements.
    cv=np.std(smooth,axis=1)/np.mean(smooth,axis=1)
    q=np.percentile(np.column_stack([smooth,cv]),[25,75],axis=0)
    spread=q[1]-q[0]
    change=spread[:-1]
    strength=math.hypot(math.sqrt(float(np.mean(change**2))),float(spread[-1]))
    return strength,change


class Features:
    def __init__(self):
        self.slot=None
        self.bucket=[]
        self.window=deque(maxlen=SLOTS)

    def push(self, t, iq):
        k=math.floor(t*SLOTS+1e-7)
        if self.slot is not None and k<self.slot:
            return None
        result=None
        if self.slot is None or k-self.slot>=SLOTS:
            self.window.clear()
            self.bucket=[]
            self.slot=k
        if k!=self.slot:
            if self.bucket:
                b=np.stack(self.bucket)
                # Mask invalid leading samples before aggregating a burst.
                row=np.ma.median(np.ma.masked_invalid(b),axis=0).filled(np.nan)
                self.window.append((self.slot,row))
            self.bucket=[]
            previous=self.slot
            self.slot=k
            if previous//STRIDE!=k//STRIDE:
                valid=[v for ts,v in self.window if k-SLOTS<=ts<k]
                if len(valid)>=MIN_VALID:
                    strength,change=measure(valid)
                    result=(k/SLOTS,strength,change,len(valid))
                else:
                    result=(k/SLOTS,None,None,len(valid))
        a=normalize(iq)
        if a is not None:
            self.bucket.append(a)
        return result


def estimate(samples, guided=False):
    """Estimate a noise floor from quiet windows, then freeze it for scoring."""
    x=np.asarray(samples,dtype=float)
    if len(x)<20:
        raise ValueError('Too few estimates for calibration')
    med=float(np.median(x))
    mad=float(1.4826*np.median(np.abs(x-med)))
    if guided:
        threshold=max(.026,2.7*med,med+6*mad)
        unstable=med>.055 or threshold>max(.095,4.5*med)
    else:
        threshold=max(.026,2.8*float(np.quantile(x,.30)))
        unstable=threshold>.15
    return threshold,unstable


class Trigger:
    """Hysteresis in 200 ms steps, with separate entry and exit persistence."""
    def __init__(self):
        self.up=0
        self.down=0
        self.open=None
        self.events=deque(maxlen=150)
        self.total=0

    def stop(self,t,cut=False):
        if self.open:
            self.open.update(end=t,interrupted=cut)
        self.open=None
        self.up=self.down=0

    def step(self,t,score):
        if score is None:
            self.stop(t,True)
            return
        if self.open:
            self.open['peak']=max(self.open['peak'],score)
            self.down=self.down+1 if score < MOTION_OFF else 0
            if self.down>=3:
                self.stop(t)
        else:
            if score >= MOTION_ON:
                if not self.up:
                    self.rise=t
                    self.peak=score
                self.up+=1
                self.peak=max(score,self.peak)
                if self.up>=2:
                    self.open=dict(start=self.rise,confirmed=t,peak=self.peak,end=None,interrupted=False)
                    self.events.append(self.open)
                    self.total+=1
                    self.up=0
            else:
                self.up=0


def evaluate(rows,events):
    """Evaluate only prescribed holdout windows. No calibration data is scored."""
    waves=[]
    for lo,hi in WAVES:
        scores=[p['score'] for p in rows if lo<=p['t']<hi+1 and p['score'] is not None]
        hits=[e for e in events if lo<=e['start']<hi+1 and not e['interrupted']]
        valid=len(scores)>=24
        waves.append(dict(hit=bool(hits) if valid else None,peak=max(scores,default=None),
                          delay=round(hits[0]['confirmed']-lo,2) if hits and valid else None))
    quiet=[p for p in rows if p['score'] is not None and any(lo<=p['t']<hi for lo,hi in QUIET)]
    valid=all(w['hit'] is not None for w in waves) and len(quiet)>=60
    return dict(valid=valid,waves=waves,quiet_checks=len(quiet),quiet_motion=sum(p['motion'] for p in quiet),
                quiet_peak=max((p['score'] for p in quiet),default=None))
