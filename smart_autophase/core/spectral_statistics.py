"""Effective exponential averages and approximate MSC bias correction.

N_eff includes the adjacent-periodogram covariance from the actual window
at 50% overlap. That overlap model assumes stationary locally white Gaussian
data. Inverting r ~= c + (1-c)^2/N_eff is an asymptotic correction, not an
exact unbiased estimator or a confidence interval for acoustic measurements.
"""
import numpy as np


class SpectralWeights:
    def __init__(self,window,hop,bins):
        if hop<len(window)//2: raise ValueError('Overlap model supports at most 50 percent overlap')
        self.rho=float((np.dot(window[:-hop],window[hop:])/np.dot(window,window))**2) if hop<len(window) else 0.
        self.total=np.zeros(bins,np.float64)
        self.square=np.zeros(bins,np.float64)
        self.adjacent=np.zeros(bins,np.float64)
        self.previous=np.zeros(bins,np.float64)
        self._work=np.empty(bins,np.float64)

    def update(self,alpha):
        retain=1-alpha
        retain_square=np.square(retain)
        self.total*=retain
        self.total+=alpha
        self.square*=retain_square
        np.square(alpha,out=self._work)
        self.square+=self._work
        self.adjacent*=retain_square
        np.multiply(alpha,retain,out=self._work)
        self._work*=self.previous
        self.adjacent+=self._work
        self.previous[:]=alpha
        np.multiply(self.adjacent,2*self.rho,out=self._work)
        self._work+=self.square
        np.maximum(self._work,1e-300,out=self._work)
        result=np.square(self.total)
        np.divide(result,self._work,out=result)
        return result


def corrected_coherence(raw,n_eff):
    raw=np.clip(raw,0,1)
    a=np.maximum(n_eff-2,0)
    term=np.maximum(n_eff*raw-1,0)
    corrected=2*term/np.maximum(np.sqrt(a*a+4*term)+a,1e-300)
    return np.clip(np.where(n_eff>2,corrected,raw),0,1)
