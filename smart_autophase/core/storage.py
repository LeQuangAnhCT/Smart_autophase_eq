import json, os, tempfile, zipfile
from typing import Any
import numpy as np
from smart_autophase.core.dsp import Trace
from smart_autophase.core.errors import AppError
from smart_autophase.core.validation import trace_data

MAX_FILE_BYTES = 50*1024*1024
MAX_EXPANDED_BYTES = 256*1024*1024


def _check_archive(path):
    if os.path.getsize(path)>MAX_FILE_BYTES: raise AppError('FILE_TOO_LARGE', 'File exceeds 50 MB')
    try:
        with zipfile.ZipFile(path) as archive:
            entries=archive.infolist()
            if len(entries)>1601 or sum(e.file_size for e in entries)>MAX_EXPANDED_BYTES: raise AppError('FILE_TOO_LARGE', 'Expanded NPZ exceeds limits')
            if len({e.filename for e in entries})!=len(entries): raise AppError('FILE_INVALID', 'Duplicate NPZ members')
            for entry in entries:
                if not entry.filename.endswith('.npy'): raise AppError('FILE_INVALID', 'Invalid NPZ member')
                with archive.open(entry) as member:
                    version=np.lib.format.read_magic(member)
                    reader=np.lib.format.read_array_header_1_0 if version==(1,0) else np.lib.format.read_array_header_2_0
                    if version not in ((1,0),(2,0)): raise AppError('FILE_INVALID', 'Unsupported NPY header')
                    shape,_,dtype=reader(member)
                    if dtype.hasobject: raise AppError('FILE_INVALID', 'Object arrays cannot be loaded')
                    if entry.filename=='metadata.npy':
                        if shape!=() or dtype.kind not in 'US' or dtype.itemsize>1048576: raise AppError('FILE_INVALID', 'Invalid metadata array')
                    elif len(shape)!=1 or not 2<=shape[0]<=100000 or dtype.kind not in 'biuf' or dtype.itemsize>8:
                        raise AppError('FILE_INVALID', 'Invalid trace arrays')
    except zipfile.BadZipFile as error:
        raise AppError('FILE_INVALID', 'Invalid NPZ archive') from error

def save(path,traces):
    if len(traces)>200: raise AppError('FILE_TOO_LARGE', 'Unsupported project: too many traces')
    for trace in traces: trace_data(trace)
    fields=('f','mag','phase','coh','rta','coh_raw','n_eff','snr_db')
    if sum(getattr(t,k).nbytes for t in traces for k in fields if getattr(t,k) is not None)>MAX_EXPANDED_BYTES-1048576: raise AppError('FILE_TOO_LARGE','Expanded NPZ exceeds limits')
    version=2 if any(float(t.delay_samples)!=int(t.delay_samples) or any(getattr(t,k) is not None for k in ('coh_raw','n_eff','snr_db')) or t.calibration or t.positions>1 for t in traces) else 1
    meta={'version':version,'traces':[{'name':t.name,'color':t.color,'fs':int(t.fs),'delay_samples':float(t.delay_samples),'role':t.role,'synthetic':bool(t.synthetic),'source_known':bool(t.source_known),'calibration':t.calibration,'positions':t.positions} for t in traces]}
    arrays: dict[str, Any]={'metadata':np.array(json.dumps(meta,ensure_ascii=False))}
    for i,t in enumerate(traces):
        for k in fields:
            if getattr(t,k) is not None: arrays[f'{i}_{k}']=getattr(t,k)
    fd,tmp=tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)),suffix='.npz'); os.close(fd)
    try:
        np.savez_compressed(tmp,**arrays)
        _check_archive(tmp)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def load(path):
    _check_archive(path)
    out=[]
    with np.load(path,allow_pickle=False) as z:
        m=json.loads(str(z['metadata']))
        if type(m['version']) is not int or m['version'] not in (1,2): raise AppError('FILE_VERSION', 'Unsupported project')
        if not isinstance(m['traces'],list) or len(m['traces'])>200: raise AppError('FILE_TOO_LARGE', 'Unsupported project')
        for i,t in enumerate(m['traces']):
            a=[np.asarray(z[f'{i}_{k}'],dtype=float) for k in ('f','mag','phase','coh','rta')]
            if a[0].ndim!=1 or any(v.shape!=a[0].shape for v in a) or len(a[0])>100000 or not np.all(np.isfinite(a[0])) or not np.all(np.diff(a[0])>0): raise ValueError('Invalid trace arrays')
            f,mag,phase,coh,rta=a
            trace=Trace(f,mag,phase,coh,rta,t['fs'],t['delay_samples'],t['name'],t['color'],t.get('role','Other'),t.get('synthetic',False),t.get('source_known','synthetic' in t))
            if m['version']==1 and float(trace.delay_samples)!=int(trace.delay_samples): raise AppError('FILE_INVALID','Fractional delay requires NPZ version 2')
            for key in ('coh_raw','n_eff','snr_db'):
                if f'{i}_{key}' in z: setattr(trace,key,np.asarray(z[f'{i}_{key}'],dtype=float))
            trace.calibration=t.get('calibration','');trace.positions=t.get('positions',1)
            if any(not isinstance(v,str) or len(v)>256 for v in (trace.name,trace.color,trace.role)): raise AppError('FILE_INVALID', 'Invalid trace text metadata')
            try: trace_data(trace)
            except AppError as error: raise AppError('FILE_INVALID', str(error)) from error
            trace.fs=int(trace.fs); trace.delay_samples=float(trace.delay_samples)
            out.append(trace)
    return out
