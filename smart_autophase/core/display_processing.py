"""Display-only smoothing; raw measurement data is not changed."""
import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.sparse import csr_matrix


class OctaveGrid:
    """Fixed interpolation weights for a frequency axis and octave bandwidth."""

    def __init__(self, f, bands, points=3072):
        self.source = f.copy()
        self.bands = bands
        self.points = points
        steps = np.diff(f)
        self.bin_width = float(steps[0]) if np.allclose(steps, steps[0]) else 0.
        log_f = np.log2(f)
        grid = np.linspace(log_f[0], log_f[-1], points)
        self.frequencies = np.exp2(grid)
        self.size = max(1, 2 * round(.5 / (bands * (grid[1] - grid[0]))) + 1)
        right = np.clip(np.searchsorted(log_f, grid, side='right'), 1, len(f) - 1)
        left = right - 1
        fraction = (grid - log_f[left]) / (log_f[right] - log_f[left])
        columns = np.column_stack((left, right)).ravel()
        weights = np.column_stack((1 - fraction, fraction)).ravel()
        self.interpolation = csr_matrix((weights, columns, np.arange(0, 2 * points + 1, 2)),
                                        shape=(points, len(f)))

    def matches(self, f, bands, points=3072):
        return self.bands == bands and self.points == points and np.array_equal(f, self.source)

    def smooth(self, data):
        return uniform_filter1d(data, size=self.size, mode='constant', cval=0.)


class LogDisplayGrid:
    """Reuse actual source bins near a fixed log grid when smoothing is off."""

    def __init__(self, f, points):
        self.source = f.copy()
        log_f = np.log2(f)
        grid = np.linspace(log_f[0], log_f[-1], points)
        right = np.clip(np.searchsorted(log_f, grid), 1, len(f)-1)
        left = right-1
        self.indices = np.unique(np.where(grid-log_f[left]<=log_f[right]-grid,left,right))
        self.frequency = f[self.indices]

    def apply(self, values, confidence, gated):
        invalid=~np.isfinite(values)
        if gated:
            invalid|=confidence<=0
        # Keep a break when decimation skipped any invalid samples.
        bad=np.logical_or.reduceat(invalid,self.indices)
        return self.frequency,np.where(bad,np.nan,values[self.indices]),confidence[self.indices]


def _phase_slope(values, confidence, bin_width):
    """Estimate the common phase slope from coherent adjacent FFT bins."""
    if bin_width <= 0:
        return 0.
    stride = max(1, (len(values) - 1) // 1024)
    left, right = values[:-1:stride], values[1::stride]
    reliable = ((confidence[:-1:stride] >= .6) & (confidence[1::stride] >= .6)
                & np.isfinite(left) & np.isfinite(right))
    offsets = (right[reliable] - left[reliable] + 180) % 360 - 180
    if len(offsets) < 16:
        return 0.
    return float(np.median(offsets)) / bin_width


def octave_smooth(f,values,confidence,bands,kind,points=3072,*,grid=None):
    """Display-only masked power/circular average, normalized at both edges."""
    if grid is None:
        grid = OctaveGrid(f,bands,points)
    def sample(data):
        return grid.interpolation @ data
    smooth = grid.smooth
    finite=np.isfinite(values)
    gated=kind in ('mag','phase')
    weights=np.where(finite,confidence if gated else 1.,0.)
    weight=smooth(sample(weights))
    finite_support=sample(finite.astype(float))
    if kind=='phase':
        # A propagation delay rotates through several turns within a wide
        # window. Average its residual and restore the phase at each center.
        slope = _phase_slope(values, confidence, grid.bin_width)
        source = np.exp(1j * np.deg2rad(np.where(finite, values - slope * f, 0)))
    elif kind=='mag':source=10**(np.clip(np.where(finite,values,0),-300,300)/10)
    else:source=np.where(finite,values,0)
    sampled=sample(source*weights)
    averaged=smooth(sampled)/np.maximum(weight,1e-30)
    valid=(weight>1e-12)&(finite_support>=.999)
    if kind=='phase':
        valid&=np.abs(averaged)>=.2
        averaged=(np.angle(averaged,deg=True) + slope * grid.frequencies + 180) % 360 - 180
    elif kind=='mag':averaged=10*np.log10(np.maximum(averaged,1e-30))
    if gated:
        support = smooth(finite_support)
        confidence = np.clip(np.minimum(sample(confidence), weight / np.maximum(support, 1e-30)), 0, 1)
    else:
        confidence = np.ones_like(grid.frequencies)
    return grid.frequencies,np.where(valid,averaged,np.nan),confidence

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
    def apply(self,key,f,y,now,phase=False,power=False):
        f=np.asarray(f); y=np.asarray(y,dtype=float); valid=np.isfinite(y); out=y.copy()
        previous=self.history.get(key)
        if previous is not None:
            pf,py,pt=previous; dt=now-pt
            if 0<dt<2 and np.array_equal(f,pf):
                both=valid&np.isfinite(py); a=-np.expm1(-dt/self.tau)
                if phase:
                    delta = (y[both] - py[both] + 180) % 360 - 180
                    out[both] = (py[both] + a * delta + 180) % 360 - 180
                elif power:
                    out[both]=10*np.log10((1-a)*10**(np.clip(py[both],-300,300)/10)+a*10**(np.clip(y[both],-300,300)/10))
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


class RenderTransition:
    """Interpolate presentation frames only, never measurement or capture data."""
    def __init__(self, duration=.20):
        self.duration=duration
        self.entries={}
        self.settled=set()
    def clear(self):
        self.entries.clear(); self.settled.clear()
    def discard(self,key):
        self.entries.pop(key,None)
        self.settled.discard(key)
    def submit(self,key,curve,f,y,now,phase=False,*,duration=None):
        f=np.asarray(f); y=np.asarray(y)
        old=self.entries.get(key)
        if old is not None and old[0] is curve and np.array_equal(old[1],f):
            if np.array_equal(old[3],y,equal_nan=True):
                return
            start=self.value(old,now)
        else:
            start=y.copy()
        valid=np.isfinite(y)
        start=np.where(valid & np.isfinite(start),start,y)
        duration = self.duration if duration is None else duration
        self.entries[key]=(curve,f,start,y.copy(),now,phase,duration)
        if np.array_equal(start,y,equal_nan=True):
            curve.setData(f,break_phase_wrap(y) if phase else y)
            self.settled.add(key)
        else:
            self.settled.discard(key)
    def value(self,entry,now):
        _,f,start,target,t,phase,duration=entry
        a=float(np.clip((now-t)/duration,0,1))
        a=a*a*(3-2*a)
        if a>=1:return target.copy()
        if phase:
            delta=(target-start+180)%360-180
            return (start+a*delta+180)%360-180
        return start+a*(target-start)
    def draw(self,now,active_curves):
        for key,entry in list(self.entries.items()):
            curve,f,_,_,t,phase,duration=entry
            if active_curves.get(key) is not curve:
                self.discard(key); continue
            if key in self.settled: continue
            values=self.value(entry,now)
            curve.setData(f,break_phase_wrap(values) if phase else values)
            if now-t>=duration: self.settled.add(key)
            # Keep the settled endpoint for the next transition, but don't
            # schedule redundant repaints: caller invokes draw only if moving.
    def moving(self,now):
        return any(key not in self.settled for key in self.entries)
