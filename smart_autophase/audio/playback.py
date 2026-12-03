"""Sample-continuous gain changes on preallocated audio buffers."""

import numpy as np

NOISE_MAX_GAIN = 10**(-10/20)
FADE_SECONDS = .030


class PinkPlayback:
    def __init__(self, waveform, fs, channels, selected, paired):
        self.waveform = waveform
        self.ramp_length = max(1, round(FADE_SECONDS * fs))
        self.channels = channels
        self.selected = selected
        self.paired = paired
        self.offset = 0
        self.gain = self.target = self.step = 0.
        self.remaining = 0
        self.indices = np.arange(1, 4097, dtype=np.float32)
        self.ramp = np.empty_like(self.indices)

    def render(self, out, frames, target):
        target = max(0., min(target, NOISE_MAX_GAIN))
        if target != self.target:
            self.target = target
            self.remaining = self.ramp_length if target != self.gain else 0
            self.step = (target-self.gain)/self.ramp_length
        if self.channels > (2 if self.paired is not None else 1):
            out.fill(0)
        output = out[:, self.selected]
        start = 0
        while start < frames:
            if not self.gain and not self.remaining:
                output[start:].fill(0)
                break
            count = min(frames-start, len(self.waveform)-self.offset)
            if self.remaining:
                count = min(count, self.remaining, len(self.ramp))
            source = self.waveform[self.offset:self.offset+count]
            dest = output[start:start+count]
            if self.remaining:
                envelope = self.ramp[:count]
                np.multiply(self.indices[:count], self.step, out=envelope)
                np.add(envelope, self.gain, out=envelope)
                self.remaining -= count
                self.gain = self.gain+self.step*count if self.remaining else self.target
                envelope[-1] = self.gain
                np.multiply(source, envelope, out=dest)
            else:
                np.multiply(source, self.gain, out=dest)
            self.offset = (self.offset+count) % len(self.waveform)
            start += count
        if self.paired is not None:
            out[:, self.paired] = output
