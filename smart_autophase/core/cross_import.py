"""Import numeric captures without inventing missing measurement metadata."""
import csv
from pathlib import Path
import numpy as np
from smart_autophase.core.dsp import Trace
from smart_autophase.core.errors import AppError
from smart_autophase.core.validation import trace_data
from smart_autophase.core import storage

def load_captures(path):
    p=Path(path)
    if p.stat().st_size>50*1024*1024:raise AppError('FILE_TOO_LARGE','File exceeds 50 MB')
    if p.suffix.lower()=='.npz':return storage.load(p)
    if p.suffix.lower()!='.csv':raise ValueError('Use an exported NPZ or CSV capture')
    fields=['frequency_hz','magnitude_db','phase_deg','coherence','rta_dbfs','measurement_delay_samples','sample_rate']
    with p.open(encoding='utf-8-sig',newline='') as fp:
        reader=csv.DictReader(fp)
        header=reader.fieldnames or []
        if not set(fields).issubset(header):raise ValueError('CSV thiếu dữ liệu Phase, Magnitude, Coherence hoặc metadata delay/sample rate')
        rows: list[list[float]]=[]
        sources=[];calibrations=[];positions=[]
        statistics: dict[str,list[float | None]]={key:[] for key in ('coh_raw','n_eff','snr_db') if key in header}
        source_fields=('synthetic','source_known','role')
        has_source=all(k in header for k in source_fields)
        for row in reader:
            if len(rows)>=100000:raise ValueError('Too many samples')
            rows.append([float(row[k]) for k in fields])
            calibrations.append(row.get('calibration',''))
            position=row.get('positions','1')
            if not isinstance(position,str) or not position.isdigit() or not 1<=int(position)<=32:raise AppError('FILE_INVALID','Invalid CSV position metadata')
            positions.append(int(position))
            for key,values in statistics.items():values.append(float(row[key]) if row[key] else None)
            if has_source:
                if row['synthetic'] not in ('0','1') or row['source_known'] not in ('0','1') or len(row['role'])>256: raise AppError('FILE_INVALID','Invalid CSV source metadata')
                sources.append((row['synthetic']=='1',row['source_known']=='1',row['role']))
    a=np.asarray(rows,dtype=float)
    if len(a)<16:raise ValueError('Insufficient samples')
    f,m,ph,c,rta,d,fs=a.T
    if not np.all(np.isfinite(f)) or f[0]<0 or not np.all(np.diff(f)>0) or not np.all(np.isfinite(c)&(c>=0)&(c<=1)):raise ValueError('Invalid frequency or coherence')
    if not np.all(np.isfinite(d)) or not np.all(np.isfinite(fs)) or not np.all(d==d[0]) or not np.all(fs==fs[0]) or fs[0] not in (44100,48000,88200,96000,192000) or abs(d[0])>fs[0]/2 or f[-1]>fs[0]/2:raise ValueError('Invalid sample rate or delay metadata')
    if sources and any(source!=sources[0] for source in sources): raise AppError('FILE_INVALID','Inconsistent CSV source metadata')
    synthetic,known,role=sources[0] if sources else (False,False,'Other')
    trace=Trace(f,m,ph,c,rta,int(fs[0]),float(d[0]),p.stem,'#65d5b4',role,synthetic,known)
    if len(set(calibrations))!=1 or len(set(positions))!=1:raise AppError('FILE_INVALID','Inconsistent CSV calibration or position metadata')
    trace.calibration=calibrations[0];trace.positions=positions[0]
    for key,values in statistics.items():
        if all(value is None for value in values):continue
        if any(value is None for value in values):raise AppError('FILE_INVALID','Incomplete CSV statistics')
        setattr(trace,key,np.asarray(values,dtype=float))
    trace_data(trace)
    return [trace]
