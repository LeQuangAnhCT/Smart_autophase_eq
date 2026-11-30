import json, os, tempfile
import numpy as np
from dsp import Trace

def save(path,traces):
    meta={'version':1,'traces':[{'name':t.name,'color':t.color,'fs':t.fs,'delay_samples':t.delay_samples,'role':t.role,'synthetic':t.synthetic} for t in traces]}
    arrays={'metadata':np.array(json.dumps(meta,ensure_ascii=False))}
    for i,t in enumerate(traces):
        for k in ('f','mag','phase','coh','rta'): arrays[f'{i}_{k}']=getattr(t,k)
    fd,tmp=tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)),suffix='.npz'); os.close(fd)
    try:
        np.savez_compressed(tmp,**arrays); os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def load(path):
    out=[]
    with np.load(path,allow_pickle=False) as z:
        m=json.loads(str(z['metadata']))
        if m['version']!=1 or len(m['traces'])>200: raise ValueError('Unsupported project')
        for i,t in enumerate(m['traces']):
            a=[np.asarray(z[f'{i}_{k}'],dtype=float) for k in ('f','mag','phase','coh','rta')]
            if a[0].ndim!=1 or any(v.shape!=a[0].shape for v in a) or len(a[0])>100000 or not np.all(np.isfinite(a[0])) or not np.all(np.diff(a[0])>0): raise ValueError('Invalid trace arrays')
            out.append(Trace(*a,int(t['fs']),int(t['delay_samples']),str(t['name']),str(t['color']),str(t.get('role','Other')),bool(t.get('synthetic',False))))
    return out
