"""Display-only smoothing; raw measurement data is not changed."""
import numpy as np

class RMSMeter:
    def __init__(self,fs,tau=.4):
        self.fs=fs; self.tau=tau; self.power=None
    def clear(self): self.power=None
    def update(self,block):
        if not len(block): return (-180.,-180.)
        p=np.mean(np.square(block,dtype=np.float64),axis=0)
        a=-np.expm1(-len(block)/(self.fs*self.tau))
        self.power=p.copy() if self.power is None else self.power+a*(p-self.power)
        return tuple(10*np.log10(np.maximum(self.power,1e-18)))

class DisplayAverage:
    def __init__(self,tau=.35):
        self.tau=tau; self.history={}
    def clear(self): self.history.clear()
    def apply(self,key,f,y,now,phase=False):
        f=np.asarray(f); y=np.asarray(y); valid=np.isfinite(y); out=y.copy()
        previous=self.history.get(key)
        if previous is not None:
            pf,py,pt=previous; dt=now-pt
            if 0<dt<2 and np.array_equal(f,pf):
                both=valid&np.isfinite(py); a=-np.expm1(-dt/self.tau)
                if phase:
                    delta=(y[both]-py[both]+180)%360-180
                    out[both]=(py[both]+a*delta+180)%360-180
                else: out[both]=py[both]+a*(y[both]-py[both])
        self.history[key]=(f.copy(),out.copy(),now)
        return out
