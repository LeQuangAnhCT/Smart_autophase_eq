"""Optional relative microphone frequency-response correction; never SPL."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import numpy as np
from smart_autophase.core.errors import AppError


@dataclass(frozen=True)
class MicrophoneCalibration:
    frequency: np.ndarray
    response_db: np.ndarray
    phase_deg: np.ndarray
    identifier: str

    def apply(self,trace):
        if trace.calibration: raise AppError('CALIBRATION_INVALID','Calibration already applied')
        out=trace.clone(trace.name,trace.color)
        supported=(trace.f>=self.frequency[0])&(trace.f<=self.frequency[-1])
        log_f=np.log(np.maximum(trace.f,self.frequency[0]))
        gain=np.interp(log_f,np.log(self.frequency),self.response_db)
        # The optional file phase is continuous/unwrapped degrees. Do not
        # guess missing full rotations from sparse manufacturer samples.
        phase=np.interp(log_f,np.log(self.frequency),self.phase_deg)
        out.mag=np.where(supported,trace.mag-gain,np.nan)
        out.phase=np.where(supported,(trace.phase-phase+180)%360-180,np.nan)
        out.coh=np.where(supported,trace.coh,0)
        out.calibration=self.identifier
        # RMS/RTA remain raw digital dBFS; there is no sensitivity/SPL calibration.
        return out


def load_microphone_calibration(path,values_are_correction=False):
    path=Path(path)
    if path.stat().st_size>2*1024*1024: raise AppError('CALIBRATION_INVALID','Calibration file exceeds 2 MiB')
    raw=path.read_bytes()
    rows: list[list[float]]=[]
    columns=None
    try:
        for line in raw.decode('utf-8-sig').splitlines():
            line=line.strip()
            if not line or line.startswith(('#','*',';')):continue
            cells=re.split(r'[,\s]+',line)
            if not rows and cells[0].lower()=='frequency_hz':
                if cells not in (['frequency_hz','response_db'],['frequency_hz','response_db','phase_deg']):raise ValueError('Invalid calibration header')
                continue
            if len(cells) not in (2,3) or len(rows)>=10000:raise ValueError('Invalid calibration rows')
            if columns is None:columns=len(cells)
            if len(cells)!=columns:raise ValueError('Inconsistent calibration columns')
            rows.append([float(value) for value in cells])
        values=np.asarray(rows,dtype=float)
        if len(values)<2 or not np.isfinite(values).all():raise ValueError('Invalid calibration values')
        frequency=values[:,0]
        if frequency[0]<=0 or frequency[-1]>192000 or not np.all(np.diff(frequency)>0) or np.max(abs(values[:,1]))>60:raise ValueError('Invalid calibration range')
        phase=values[:,2] if columns==3 else np.zeros(len(values))
        if np.max(abs(phase))>3600:raise ValueError('Invalid calibration phase')
        sign=-1 if values_are_correction else 1
        digest=hashlib.sha256(raw+str(values_are_correction).encode()).hexdigest()[:16]
        identifier=path.name[:180]+':'+digest
        return MicrophoneCalibration(frequency.copy(),sign*values[:,1],sign*phase,identifier)
    except (UnicodeError,ValueError,IndexError) as error:
        raise AppError('CALIBRATION_INVALID',str(error)) from error
