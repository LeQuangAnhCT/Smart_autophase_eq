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


def split_confidence(values,confidence,threshold,clarity):
    """Trusted line unchanged by clarity. Only the dim visibility floor moves."""
    y=np.asarray(values,dtype=float)
    c=np.asarray(confidence,dtype=float)
    trust=float(np.clip(threshold,0,1))
    detail=float(np.clip(clarity,0,100))/100
    floor=trust*(1-detail)
    valid=np.isfinite(y)&np.isfinite(c)&(c>0)
    strong=valid&(c>=trust)
    weak=valid&~strong&(c>=floor)&(detail>0)
    # Add the adjacent trusted endpoint to a weak segment for continuity.
    adjacent=np.r_[False,weak[:-1]]|np.r_[weak[1:],False] if len(weak) else weak
    dim=weak|(strong&adjacent)
    return np.where(strong,y,np.nan),np.where(dim,y,np.nan)

def break_phase_wrap(values):
    y=np.asarray(values,dtype=float).copy()
    y[1:][np.abs(np.diff(y))>180]=np.nan
    return y
