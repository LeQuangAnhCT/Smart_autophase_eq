import unittest
import numpy as np
from smart_autophase.core.spectrum_processing import rms_bin_power,spectrum_values,spectrum_history_row

class SpectrumTests(unittest.TestCase):
    def test_sine_rms_energy(self):
        fs=48000;n=48000;t=np.arange(n)/fs
        x=.5*np.sin(2*np.pi*1000*t);w=np.hanning(n)
        amp=2*abs(np.fft.rfft(x*w))/w.sum();amp[[0,-1]]/=2
        f=np.fft.rfftfreq(n,1/fs);rta=20*np.log10(np.maximum(amp,1e-9))
        power=rms_bin_power(f,rta,fs)
        self.assertAlmostEqual(float(power.sum()),.125,places=6)
        fc,db=spectrum_values(f,rta,fs,3)
        i=np.argmin(abs(fc-1000));self.assertAlmostEqual(db[i],10*np.log10(.125),places=4)
        self.assertEqual(len(spectrum_history_row(f,rta,fs,np.linspace(1.4,4.2,384))),384)
    def test_dc_nyquist_energy(self):
        n=4096;fs=48000;w=np.hanning(n);x=np.ones(n)*.2
        amp=2*abs(np.fft.rfft(x*w))/w.sum();amp[[0,-1]]/=2
        p=rms_bin_power(np.fft.rfftfreq(n,1/fs),20*np.log10(np.maximum(amp,1e-9)),fs)
        self.assertAlmostEqual(float(p.sum()),.04,places=6)
