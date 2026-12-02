"""Pure endpoint selection policy. No driver opening, installation or reinitialization."""
import re
from collections import Counter

VENDORS={
    'focusrite':('focusrite','scarlett','clarett','saffire'),
    'behringer':('behringer','umc','u-phoria','x air','xr18'),
    'motu':('motu',),
    'rme':('rme','fireface','babyface','digiface'),
    'audient':('audient','evo 4','evo 8','evo 16'),
    'steinberg':('steinberg','yamaha','ur22','ur44'),
    'presonus':('presonus','audiobox','studio 24c'),
    'm-audio':('m-audio','m audio','m-track','air 192'),
    'tascam':('tascam',),
    'ssl':('solid state logic','ssl 2','ssl 12'),
    'universal audio':('universal audio','volt 2','apollo'),
    'arturia':('arturia','minifuse','audiofuse'),
    'zoom':('zoom uac','zoom livetrak','zoom ams'),
    'roland':('roland','rubix'),
    'allen & heath':('allen & heath','qu-','sq-','cq-'),
    'soundcraft':('soundcraft','signature 12','ui24'),
    'dante':('dante virtual soundcard','dante via'),
    'esi':('esi u','esi maya'),
    'dbx':('dbx',),
}
BAD=('noise-cancelling','noise cancelling','noise cancellation','microphone array','mic array','realtek','intel smart sound','sound mapper','primary sound','stereo mix','bluetooth','hands-free','virtual cable','voicemeeter','intelligo','system virtual','pc speaker','asus utility','webcam')
def clean(name):
    return re.sub(r'\s+',' ',str(name).casefold()).strip()

def vendor(name):
    s=clean(name)
    for key,aliases in VENDORS.items():
        if any(re.search(r'(?<![a-z0-9])'+re.escape(a)+r'(?![a-z0-9])',s) for a in aliases): return key
    return None

def undesirable(name):
    return any(x in clean(name) for x in BAD)

def external(name):
    s=clean(name)
    return bool(vendor(s) or ('usb' in s and any(k in s for k in ('audio','interface','sound')) and not undesirable(s)))

def identity(name):
    s=clean(name)
    # Windows endpoints commonly wrap the adapter's friendly name in parentheses.
    tails=re.findall(r'\(([^()]*)\)',s)
    for tail in reversed(tails):
        if vendor(tail) or 'usb' in tail: return re.sub(r'[^a-z0-9]+',' ',tail).strip()
    return re.sub(r'[^a-z0-9]+',' ',s).strip()

def host_priority(host):
    s=host.upper()
    return 0 if 'WASAPI' in s else 1 if 'ASIO' in s else 2 if 'DIRECTSOUND' in s else 3 if 'MME' in s else 4

def input_key(row):
    # row = (id, max_input, max_output, host, name, default)
    i,n,o,h,name,default=row
    return (host_priority(h)>1, not external(name), undesirable(name), host_priority(h), not default, -n, i)

def best_input(rows):
    eligible=[r for r in rows if r[1]>=2]
    if not eligible:return None
    best=min(eligible,key=input_key)
    # Do not silently select a built-in mic array / virtual input as a TF engine.
    return best if external(best[4]) and not undesirable(best[4]) and host_priority(best[3])<=1 else None

def output_candidates(row, outputs):
    # output row = (id, max_output, host, name, default)
    if row is None:return [],None
    i,n,o,h,name,default=row
    candidates=[x for x in outputs if x[2]==h and ('ASIO' not in h.upper() or x[0]==i)]
    def rank(x):
        return (x[0]!=i,identity(x[3])!=identity(name),vendor(x[3])!=vendor(name),undesirable(x[3]),not x[4],x[0])
    candidates.sort(key=rank)
    exact=[x for x in candidates if x[0]==i or identity(x[3])==identity(name)]
    if len(exact)==1:return candidates,exact[0]
    if exact:
        same_id=[x for x in exact if x[0]==i]
        return candidates,same_id[0] if len(same_id)==1 else None
    brand=vendor(name)
    # Do not auto-pair two ambiguous devices from the same manufacturer.
    matches=[x for x in candidates if brand and vendor(x[3])==brand and not undesirable(x[3])]
    return candidates,matches[0] if len(matches)==1 else None

def signature(inputs,outputs):
    return tuple(sorted(tuple(x) for x in inputs)),tuple(sorted(tuple(x) for x in outputs))
