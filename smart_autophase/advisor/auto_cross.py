"""Offline crossover advisor. Observed acoustic overlap, not a manufacturer's preset."""
import numpy as np
from scipy.ndimage import median_filter
from smart_autophase.core.dsp import eq_curve
from smart_autophase.advisor import analysis as advisor
from smart_autophase.core.errors import AppError
from smart_autophase.core.measurement_quality import analysis_bins

# Model names are identification only; no guessed manufacturer limits/presets.
RCF_MODELS={
 'FULL': ['ART 712-A','ART 715-A','ART 732-A','ART 735-A','ART 932-A','ART 935-A','NX 32-A','NX 45-A','NX 932-A','NX 945-A','HDL 6-A','HDL 10-A','HDL 20-A','HDL 30-A'],
 'SUB': ['SUB 705-AS','SUB 708-AS','SUB 8003-AS','SUB 8004-AS','SUB 8006-AS','SUB 8008-AS'],
}
TARGETS={'Flat':(0.,0.),'Live':(2.,-2.),'Vocal':(0.,-1.),'DJ':(4.,-2.),'Outdoor':(2.,-1.)}
PAIRS={2:[('SUB','FULL',40.,180.)],3:[('LOW','MID',40.,1600.),('MID','HIGH',200.,10000.)]}

def complex_samples(t,f,threshold=.8):
    m,p,c,v=advisor.sample(t,f)
    valid=v&(c>=threshold)
    return 10**(m/20)*np.exp(1j*p),m,c,valid

def crossover(a,b,lo,hi,threshold=.8):
    if a.positions>1 or b.positions>1: raise AppError('NO_PHASE','Position averages cannot determine crossover phase')
    if a.calibration!=b.calibration:raise AppError('CALIBRATION_MISMATCH')
    if not np.isfinite([lo,hi,threshold]).all() or not 0<=threshold<=1: raise AppError('INVALID_INPUT', 'Invalid crossover parameters')
    if not a.source_known or not b.source_known: raise AppError('CSV_PROVENANCE')
    if not 20<=lo<hi<=min(a.fs,b.fs)*.45: raise ValueError('Invalid crossover search band')
    if a.synthetic!=b.synthetic or a.fs!=b.fs or a.delay_samples!=b.delay_samples:
        raise ValueError('Different capture clock, compensation or source type')
    f=np.geomspace(lo/np.sqrt(2),min(hi*np.sqrt(2),a.fs*.45),1000)
    x,ma,ca,va=complex_samples(a,f,threshold); y,mb,cb,vb=complex_samples(b,f,threshold)
    if min(va.sum(),vb.sum())<20:return {'status':'low_coherence','candidates':[]}
    valid=va&vb&(ma>=np.percentile(ma[va],85)-18)&(mb>=np.percentile(mb[vb],85)-18)&(abs(ma-mb)<=10)
    phase=np.angle(x*np.conj(y),deg=True)
    score_sum=20*np.log10(np.maximum(abs(x+y),1e-12)/np.maximum(abs(x)+abs(y),1e-12))
    native_support=[analysis_bins(t,phase=True,min_coherence=threshold) for t in (a,b)]
    candidates=[]
    for fc in np.geomspace(lo,hi,100):
        band=(f>=fc/2**.25)&(f<=fc*2**.25)
        good=band&valid
        if good.sum()<12 or good.sum()<.85*band.sum():continue
        # Require independent measured bins, not just interpolated points.
        bins=min(np.count_nonzero((t.f>=fc/2**.25)&(t.f<=fc*2**.25)&support)
                 for t,support in zip((a,b),native_support))
        if bins<6:continue
        delta=float(np.median(abs(phase[good])))
        p90=float(np.percentile(abs(phase[good]),90))
        variation=float(np.rad2deg(np.sqrt(max(0.,-2*np.log(max(abs(np.mean(np.exp(1j*np.deg2rad(phase[good])))),1e-9))))))
        imbalance=float(np.median(abs(ma[good]-mb[good])))
        loss=float(np.median(score_sum[good]))
        if delta>45 or p90>75 or variation>30 or imbalance>6:continue
        score=100-0.65*delta-0.25*p90-variation*.4-imbalance*3+loss*3
        candidates.append(dict(hz=round(float(fc),1),score=round(score,1),phase_deg=round(delta,1),phase_p90_deg=round(p90,1),coherence=round(float(np.mean(np.minimum(ca[good],cb[good]))),3),imbalance_db=round(imbalance,1),sum_loss_db=round(loss,2)))
    if not candidates:return {'status':'no_aligned_overlap','candidates':[]}
    best=max(candidates,key=lambda z:z['score']); near=[z for z in candidates if z['score']>=best['score']-8]
    # Only contiguous candidate region around the winner.
    ordered=sorted(near,key=lambda z:z['hz']); idx=ordered.index(best); l=r=idx
    while l>0 and ordered[l]['hz']/ordered[l-1]['hz']<1.04:l-=1
    while r+1<len(ordered) and ordered[r+1]['hz']/ordered[r]['hz']<1.04:r+=1
    return {'status':'candidate','best':best,'range_hz':[ordered[l]['hz'],ordered[r]['hz']], 'candidates':sorted(candidates,key=lambda z:-z['score'])[:5]}

def eq_advice(t,lo,hi,target='Live',environment='Indoor / reflective'):
    # Relative target anchored to measured passband median; avoid flattening absolute TF gain.
    hi=min(hi,t.fs*.45)
    if hi<=lo:return {'status':'no_band','filters':[]}
    f=np.geomspace(lo,hi,500); h,m,c,v=complex_samples(t,f,.85)
    if v.sum()<30:return {'status':'low_coherence','filters':[]}
    top=np.percentile(m[v],85); good=v&(m>=top-12)
    if good.sum()<30:return {'status':'no_passband','filters':[]}
    bass,treble=TARGETS.get(target,(0,0))
    def tilt(ff):return np.interp(np.log(np.maximum(ff,20)),np.log([20,100,1000,16000,24000]),[bass,bass,0,treble,treble])
    anchor=float(np.median((m-tilt(f))[good]))
    copy=t.clone(t.name,t.color); copy.mag=copy.mag-tilt(copy.f)
    result=advisor.trace_report(copy,lo,hi,anchor,environment)
    # Never prescribe automatic boosts, deep/narrow null repair or aggressive filters.
    result['filters']=[p for p in result['filters'] if -6<=p['gain']<0 and .4<=p['q']<=5]
    result['target_anchor_db']=round(anchor,2)
    return result

def analyze(traces,mode,target='Live',environment='Indoor / reflective'):
    if mode not in (2,3) or target not in TARGETS or environment not in advisor.PROFILES: raise AppError('INVALID_INPUT', 'Invalid crossover options')
    expected=('FULL','SUB') if mode==2 else ('LOW','MID','HIGH')
    if set(traces)!=set(expected):raise ValueError('Capture all required channels')
    if len({(t.fs,t.delay_samples,t.synthetic) for t in traces.values()})!=1:raise ValueError('Captures must share sample rate and reference delay')
    pairs=[]
    for low,high,lo,hi in PAIRS[mode]:
        a,b=traces[low],traces[high]
        result=crossover(a,b,lo,hi); result.update(low=low,high=high)
        if result['status']=='candidate':
            fc=result['best']['hz']; band=(fc/2**.25,fc*2**.25)
        else:band=(lo,hi)
        result['alignment']=advisor.pair_report(a,b,*band,environment,True)
        pairs.append(result)
    ranges={'FULL':(100,16000),'SUB':(30,100),'LOW':(30,300),'MID':(300,3000),'HIGH':(3000,16000)}
    # Do not EQ around a proposed crossover until the new filters have been measured.
    for p in pairs:
        if p['status']=='candidate':
            fc=p['best']['hz']; a,b=p['low'],p['high']
            ranges[a]=(ranges[a][0],min(ranges[a][1],fc/2**.5))
            ranges[b]=(max(ranges[b][0],fc*2**.5),ranges[b][1])
    eq={k:eq_advice(t,*ranges[k],target,environment) for k,t in traces.items()}
    return {'pairs':pairs,'eq':eq,'target':target,'synthetic':next(iter(traces.values())).synthetic,
            'note':'Observed overlap only; confirm manufacturer limits and remeasure after crossover changes. Three-way pair delay suggestions are not jointly optimized.'}
