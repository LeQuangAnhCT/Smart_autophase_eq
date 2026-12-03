"""Conservative, deterministic system advisor; thresholds are configurable heuristics."""
from itertools import combinations
import numpy as np
from scipy import signal
from smart_autophase.core.dsp import Trace, propose_eq, eq_curve, narrow_dips
from smart_autophase.core.errors import AppError
from smart_autophase.core.measurement_quality import analysis_bins
from smart_autophase.core.validation import analysis_range

ROLES = ['Full / Main','Sub','Low','Mid','High','Monitor','Fill','Delay speaker','Other']
PROFILES = {
    'Outdoor / open air': (.80,4.,5.,'Check wind, noise, ground reflections and audience positions.'),
    'Indoor / reflective': (.85,3.,3.,'Confirm peaks at multiple mic positions; reflections are not speaker EQ.'),
    'Small room / studio': (.85,3.,4.,'Room modes and deep nulls: try placement and treatment before EQ.'),
    'Large hall / arena': (.85,3.,3.,'Check coverage, overlap and multiple audience zones.'),
    'Stage / monitor': (.85,3.,4.,'Measure each monitor separately; feedback margin requires a separate test.'),
}
def regions(f, mask, minimum=3):
    edges=np.flatnonzero(np.diff(np.r_[False,mask,False].astype(int)))
    return [(round(float(f[a]),1),round(float(f[b-1]),1)) for a,b in zip(edges[::2],edges[1::2]) if b-a>=minimum]

def sample(t,f):
    # Adjacent finite FFT bins only. Never bridge invalid measurement gaps.
    idx=np.searchsorted(t.f,f); j=np.clip(idx,1,len(t.f)-1); i=j-1
    w=(f-t.f[i])/(t.f[j]-t.f[i])
    mag=t.mag[i]*(1-w)+t.mag[j]*w
    coh=np.minimum(t.coh[i],t.coh[j])
    ph=np.deg2rad(t.phase[i]); step=np.angle(np.exp(1j*np.deg2rad(t.phase[j]-t.phase[i])))
    phase=ph+w*step-2*np.pi*f*t.delay_samples/t.fs
    support=analysis_bins(t)
    adjacent=support[i]&support[j]
    # Keep weak live bins out of both the sampled result and contextual
    # calculations such as the local magnitude median used for notch rejection.
    mag=np.where(adjacent,mag,np.nan)
    phase=np.where(adjacent,phase,np.nan)
    valid=(idx>0)&(idx<len(t.f))&(f>=2*np.median(np.diff(t.f)))&(f<=t.fs*.45)&np.isfinite(mag)&np.isfinite(phase)&np.isfinite(coh)
    return mag,phase,coh,valid

def trace_report(t,lo,hi,target,environment):
    analysis_range(lo,min(hi,t.fs*.45),t.fs,target)
    if environment not in PROFILES: raise AppError('INVALID_INPUT', 'Invalid environment')
    if not t.source_known: raise AppError('CSV_PROVENANCE')
    threshold,cap,qcap,note=PROFILES[environment]
    f=np.geomspace(lo,min(hi,t.fs*.45),360)
    mag,ph,coh,valid=sample(t,f)
    if t.positions>1:
        valid=(f>=max(2*np.median(np.diff(t.f)),t.f[0]))&(f<=min(t.f[-1],t.fs*.45))&np.isfinite(mag)&np.isfinite(coh)
    good=valid&(coh>=threshold)
    out={'name':t.name,'role':t.role,'synthetic':t.synthetic,'environment':environment,'environment_note':note,'coherence_min':threshold,'filters':[],'regions':[]}
    if good.sum()<24:
        out['status']='remeasure: insufficient coherent data'; return out
    # Role-independent acoustic passband estimate; target is relative TF dB, not SPL.
    top=float(np.percentile(mag[good],85)); active=valid&(mag>=top-18)
    reliable=good&active
    out['usable_bands_hz']=regions(f,reliable)
    for mask,kind in [(valid&active&~good,'low_coherence'),(good&(mag<target-6)&(mag>=top-30),'dip_no_boost'),(reliable&(mag>target+2),'peak_review')]:
        out['regions'] += [{'kind':kind,'hz':r} for r in regions(f,mask,5)]
    # Fit only within an observed coherent passband. Explicit target, conservative cuts.
    if reliable.sum()>=30:
        bands=regions(f,reliable,12)
        if bands:
            a,b=max(bands,key=lambda x: np.log(x[1]/x[0]) if x[0]>0 else 0)
            if b>a and b/a>1.15:
                masked=t.clone(t.name,t.color)
                masked.coh=np.where((t.f>=a)&(t.f<=b)&(t.mag>=top-18),t.coh,0)
                try:
                    candidates=propose_eq(masked,a,b,target,max_filters=4,min_coh=threshold)
                    filters=[]
                    mask=reliable&(f>=a)&(f<=b)&~narrow_dips(f,mag)
                    residual=mag[mask]-target
                    weights=coh[mask]**2
                    for p in candidates:
                        p=dict(p,gain=round(max(-cap,p['gain']),2),q=min(qcap,p['q']))
                        # Avoid cut candidates at a local null or untrusted center.
                        k=int(np.argmin(abs(f-p['frequency'])))
                        if not reliable[k] or mag[k]<target+1: continue
                        change,_=eq_curve(f[mask],t.fs,[p])
                        if len(residual) and np.average((residual+change)**2,weights=weights)<np.average(residual**2,weights=weights)-.03:
                            filters.append(p); residual+=change
                    out['filters']=filters
                except ValueError as e: out['eq_note']=str(e)
    out['status']='review'; out['note']='Verify cuts at multiple positions. Do not EQ crossover rolloff or boost cancellation.'
    return out

def pair_report(a,b,lo,hi,environment,confirmed=False,max_ms=30):
    if a.positions>1 or b.positions>1: raise AppError('NO_PHASE','Position averages have no phase reference')
    if a.calibration!=b.calibration:raise AppError('CALIBRATION_MISMATCH')
    analysis_range(lo,min(hi,a.fs*.45,b.fs*.45),min(a.fs,b.fs))
    if environment not in PROFILES or not np.isfinite(max_ms) or not 0<max_ms<=500: raise AppError('INVALID_INPUT', 'Invalid pair parameters')
    if not a.source_known or not b.source_known: raise AppError('CSV_PROVENANCE')
    threshold,_,_,_=PROFILES[environment]
    out={'a':a.name,'b':b.name,'roles':[a.role,b.role],'regions':[]}
    if not confirmed or a.synthetic!=b.synthetic:
        out['status']='blocked: confirm same mic position, clock, reference and unchanged gain; never mix demo and real'; return out
    f=np.geomspace(lo,min(hi,a.fs*.45,b.fs*.45),420)
    ma,pa,ca,va=sample(a,f); mb,pb,cb,vb=sample(b,f)
    va=va&(ca>=threshold); vb=vb&(cb>=threshold)
    if min(va.sum(),vb.sum())<25:
        out['status']='remeasure: low coherence'; return out
    # Both responses must be significant and within 12 dB of each other.
    active=(ma>=np.percentile(ma[va],85)-18)&(mb>=np.percentile(mb[vb],85)-18)&(abs(ma-mb)<=12)
    valid=va&vb&active
    bands=regions(f,valid,12)
    out['overlap_bands_hz']=bands
    if not bands:
        out['status']='no reliable crossover overlap'; return out
    band=max(bands,key=lambda r:np.log(r[1]/r[0]))
    valid=valid&(f>=band[0])&(f<=band[1])
    if valid.sum()<18 or band[1]/band[0]<1.18:
        out['status']='overlap too narrow to resolve delay reliably'; return out
    delta=np.abs(np.rad2deg(np.angle(np.exp(1j*(pb-pa)))))
    for mask,kind in [(valid&(delta<=45),'phase_aligned'),(valid&(delta>45)&(delta<120),'phase_attention'),(valid&(delta>=120),'phase_cancellation_risk')]:
        out['regions'] += [{'kind':kind,'hz':r} for r in regions(f,mask)]
    ff=f[valid]; x=10**(ma[valid]/20)*np.exp(1j*pa[valid]); y=10**(mb[valid]/20)*np.exp(1j*pb[valid])
    norm=(abs(x)+abs(y))**2; weight=2*abs(x)*abs(y)/norm
    ds=np.linspace(-max_ms,max_ms,1201)
    z=np.exp(-2j*np.pi*ds[:,None]*ff[None,:]/1000)
    def score(v): return np.average(abs(x+v*y)**2/norm,axis=-1,weights=weight)
    normal=score(z); inverse=score(-z); scores=np.stack([normal,inverse])
    baseline=float(score(1)); best=float(scores.max())
    # Prefer no polarity flip / minimal delay among near-equivalent candidates.
    choices=np.argwhere(scores>=best-.003)
    pol,i=min(choices,key=lambda p:(abs(ds[p[1]])+2*p[0],p[0]))
    d=float(ds[i]); selected=float(scores[pol,i])
    ambiguous=bool(np.any((np.abs(ds[choices[:,1]]-d)>1.5)|(choices[:,0]!=pol)))
    limited=abs(d)>=max_ms-.1
    if selected-baseline<.015:
        d=0.; pol=0; selected=baseline; status='already aligned / no material improvement'
    else: status='ambiguous: inspect alternate solutions' if ambiguous or limited else 'candidate: verify combined measurement'
    out.update(status=status,focus_hz=band,median_phase_difference_deg=round(float(np.median(delta[valid])),1),
        delay_a_ms=round(max(0,-d),3),delay_b_ms=round(max(0,d),3),invert_b=bool(pol),
        score_before=round(baseline,3),score_after=round(selected,3),ambiguous=ambiguous,search_limit=limited,
        note='Pair-only candidate, not a global multi-way solution. Apply nothing automatically. Measure combined response; validate at other positions.')
    return out

def system_report(traces,lo,hi,target,environment,confirmed=False):
    if not 20<=lo<hi<=20000: raise ValueError('Invalid analysis range')
    if not 1<=len(traces)<=8: raise ValueError('Select 1–8 traces')
    if any(min(hi,t.fs*.45)<=lo for t in traces): raise ValueError('Range exceeds sample-rate limit')
    return {'environment':environment,'target_db':target,'range_hz':[lo,hi],
        'thresholds_are_heuristics':True,'traces':[trace_report(t,lo,hi,target,environment) for t in traces],
        'pairs':[pair_report(a,b,lo,hi,environment,confirmed) for a,b in combinations(traces,2)]}

def api_points(t,lo,hi):
    f=np.geomspace(lo,min(hi,t.fs*.45),180); mag,ph,coh,valid=sample(t,f)
    if t.positions>1:
        valid=(f>=max(2*np.median(np.diff(t.f)),t.f[0]))&(f<=min(t.f[-1],t.fs*.45))&np.isfinite(mag)&np.isfinite(coh)
    result={'name':t.name,'role':t.role,'synthetic':t.synthetic,'sample_rate':t.fs,
        'compensation_ms':t.delay_samples*1000/t.fs,'columns':['Hz','dB','phase_deg_common_reference','coherence'],
        'points':[[round(float(a),2),round(float(b),2),None if t.positions>1 else round(float(np.rad2deg(c)%360 if np.rad2deg(c)%360<180 else np.rad2deg(c)%360-360),2),round(float(d),3)] for a,b,c,d in zip(f[valid],mag[valid],ph[valid],coh[valid])]}
    if t.positions>1:result.update(positions=t.positions,phase_available=False)
    return result

SCENARIOS = {
    'Full + Sub / aligned': ('Sub','Full / Main',90,0,False,'clean'),
    'Full + Sub / late sub': ('Full / Main','Sub',90,4,False,'clean'),
    'Full + Sub / polarity reversed': ('Sub','Full / Main',90,0,True,'clean'),
    'Sub + Low / room mode': ('Sub','Low',80,2,False,'room'),
    'Low + Mid / crossover': ('Low','Mid',350,1.5,False,'clean'),
    'Mid + High / crossover': ('Mid','High',2200,.5,False,'clean'),
    'Main + Fill / propagation delay': ('Full / Main','Fill',None,8,False,'clean'),
    'Main + Delay speaker': ('Full / Main','Delay speaker',None,15,False,'clean'),
    'Monitor / reflected response': ('Monitor',None,None,0,False,'room'),
    'Full + Sub / low coherence': ('Sub','Full / Main',90,3,False,'noise'),
    'Full + Sub / no overlap': ('Sub','Full / Main',90,0,False,'gap'),
    'Four-way / Sub Low Mid High': ('Sub','Low',80,0,False,'four'),
    'Full / deep cancellation': ('Full / Main',None,None,0,False,'null'),
}
def synthetic_case(name):
    a,b,fc,delay,invert,kind=SCENARIOS[name]
    fs=48000; f=np.fft.rfftfreq(65536,1/fs)
    def filt(fc,mode):
        sos=signal.butter(2,fc,fs=fs,btype=mode,output='sos')
        return signal.sosfreqz(sos,worN=f,fs=fs)[1]**2
    def build(role,h,ms=0,polarity=False,index=0):
        h=h.copy()*np.exp(-2j*np.pi*f*ms/1000)*(-1 if polarity else 1)
        coh=np.full(len(f),.96)
        if kind=='room': h*= (1+.72*np.exp(-2j*np.pi*f*.007))*(1+1.7*np.exp(-.5*(np.log(np.maximum(f,1)/65)/.12)**2))
        if kind=='null': h*=1-.95*np.exp(-2j*np.pi*f*.003)
        if kind=='noise': coh[(f>=40)&(f<=200)]=.35
        mag=20*np.log10(np.maximum(abs(h),1e-9)); coh[mag<-45]=.25
        # Stored phase uses independent compensation, exactly as real captures do.
        compensation=int(round(ms*fs/1000))
        phase=np.angle(h*np.exp(2j*np.pi*f*compensation/fs),deg=True)
        return Trace(f.copy(),mag,phase,coh,mag-40,fs,compensation,'SYNTH '+role,['#65d78d','#f5c568','#65aaff','#c797fa'][index],role,True)
    if kind=='four':
        return [build('Sub',filt(80,'lowpass'),index=0),build('Low',filt(80,'highpass')*filt(350,'lowpass'),index=1),build('Mid',filt(350,'highpass')*filt(2200,'lowpass'),1,index=2),build('High',filt(2200,'highpass'),.5,index=3)]
    if fc is None: ha=hb=np.ones(len(f),complex)
    else:
        low_a=a in ('Sub','Low','Mid') and not (a=='Mid' and b=='Low')
        ha=filt(fc,'lowpass' if low_a else 'highpass'); hb=filt(fc,'highpass' if low_a else 'lowpass')
        if kind=='gap': ha=filt(45,'lowpass'); hb=filt(200,'highpass')
    traces=[build(a,ha,index=0)]
    if b: traces.append(build(b,hb,delay,invert,index=1))
    return traces
