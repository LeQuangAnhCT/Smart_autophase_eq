"""Import numeric captures without inventing missing measurement metadata."""
import csv
from pathlib import Path
import numpy as np
from dsp import Trace
import storage

def load_captures(path):
    p=Path(path)
    if p.stat().st_size>50*1024*1024:raise ValueError('File exceeds 50 MB')
    if p.suffix.lower()=='.npz':return storage.load(p)
    if p.suffix.lower()!='.csv':raise ValueError('Use an exported NPZ or CSV capture')
    fields=['frequency_hz','magnitude_db','phase_deg','coherence','rta_dbfs','measurement_delay_samples','sample_rate']
    with p.open(encoding='utf-8-sig',newline='') as fp:
        reader=csv.DictReader(fp)
        if not set(fields).issubset(reader.fieldnames or []):raise ValueError('CSV thiếu dữ liệu Phase, Magnitude, Coherence hoặc metadata delay/sample rate')
        rows=[]
        for row in reader:
            if len(rows)>=100000:raise ValueError('Too many samples')
            rows.append([float(row[k]) for k in fields])
    a=np.asarray(rows,dtype=float)
    if len(a)<16:raise ValueError('Insufficient samples')
    f,m,ph,c,rta,d,fs=a.T
    if not np.all(np.isfinite(f)) or f[0]<0 or not np.all(np.diff(f)>0) or not np.all(np.isfinite(c)&(c>=0)&(c<=1)):raise ValueError('Invalid frequency or coherence')
    if not np.all(np.isfinite(d)) or not np.all(np.isfinite(fs)) or not np.all(d==d[0]) or not np.all(fs==fs[0]) or fs[0] not in (44100,48000,88200,96000,192000) or d[0]!=int(d[0]) or abs(d[0])>fs[0]/2 or f[-1]>fs[0]/2:raise ValueError('Invalid sample rate or delay metadata')
    return [Trace(f,m,ph,c,rta,int(fs[0]),int(d[0]),p.stem,'#65d5b4','Other',False)]
