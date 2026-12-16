"""Export the measured C5 CSI, following the CSI array layout in wifi_csi_sniffer."""
from __future__ import annotations

import csv
from datetime import datetime
import io
from itertools import islice
from pathlib import Path
import sys

import h5py
import numpy as np
from receiver import BINS


def convert(path, destination):
    with path.open(newline='') as src, h5py.File(destination, 'w') as f:
        f.attrs.update(receiver='ESP32-C5', field='L-LTF', bandwidth_hz=20000000,
                       csi_units='signed 8-bit channel estimates in device units',
                       timestamp_units='host UTC, microseconds since Unix epoch',
                       missing='NaN', layout='frame, receiver, subcarrier')
        frames = f.create_group('frames')
        f.create_dataset('subcarrier_index', data=np.asarray(BINS, dtype='i1'))
        schema = {'timestamp':('u8',()), 'device_us':('u8',()), 'rx_us':('u4',()),
                  'frame_index':('u8',()),'rssi_dbm':('i2',(1,)), 'noise_dbm':('i2',(1,)),
                  'channel':('u2',()), 'first_word_invalid':('u1',()), 'phy':('u1',()),
                  'csi_real':('f4',(1,52)), 'csi_imag':('f4',(1,52))}
        for name,(dtype,shape) in schema.items():
            frames.create_dataset(name,(0,*shape),dtype=dtype,maxshape=(None,*shape),chunks=True,compression='gzip')
        reader = csv.DictReader(src)
        n = 0
        while rows := list(islice(reader, 512)):
            for name, ds in frames.items():
                if name in ('csi_real','csi_imag'):
                    prefix = 'I_' if name == 'csi_real' else 'Q_'
                    a = [[float(row[prefix+str(k)] or 'nan') for k in BINS] for row in rows]
                elif name == 'timestamp':
                    a = [round(datetime.fromisoformat(row['host_utc']).timestamp()*1e6) for row in rows]
                else:
                    field = 'frame' if name == 'frame_index' else name
                    a = [int(row[field]) for row in rows]
                ds.resize(n+len(rows), axis=0)
                ds[n:] = np.asarray(a,dtype=ds.dtype).reshape(len(rows),*ds.shape[1:])
            n += len(rows)


def as_bytes(path):
    out = io.BytesIO()
    convert(path,out)
    return out.getvalue()


if __name__ == '__main__':
    import os
    os.umask(0o077)
    src = Path(sys.argv[1])
    dst = src.with_suffix('.h5')
    if dst.exists():
        raise SystemExit('Output already exists.')
    convert(src,dst)
    print(dst)
