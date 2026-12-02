"""Bounded single-producer/single-consumer audio input for CPython 3.12."""
import queue

import numpy as np


class AudioRing:
    """Only the callback (or Demo) writes and only the DSP worker reads.

    Publish the block sequence after copying samples and metadata. The reader
    advances its sequence after copying into private storage. NumPy may release
    the GIL during either copy, so an unpublished slot is never reusable.
    """

    def __init__(self, capacity, maxsize=128):
        self.capacity = capacity
        self.maxsize = maxsize
        self._samples = np.empty((capacity, 2), dtype=np.float32)
        self._ends = [0] * maxsize
        self._epochs = [0] * maxsize
        self._head = self._tail = 0
        self._written = self._consumed = 0

    def qsize(self):
        tail = self._tail
        return self._head - tail

    def empty(self):
        return self.qsize() == 0

    def write(self, data, epoch, ref=0, mic=1):
        size = len(data)
        if self._head - self._tail >= self.maxsize:
            return False
        if size > self.capacity - (self._written - self._consumed):
            return False
        start = self._written % self.capacity
        first = min(size, self.capacity - start)
        if first == size:
            self._copy_channels(self._samples[start:start + size], data, ref, mic)
        else:
            self._copy_channels(self._samples[start:start + first], data[:first], ref, mic)
            self._copy_channels(self._samples[:size - first], data[first:], ref, mic)
        slot = self._head % self.maxsize
        self._epochs[slot] = epoch
        self._written += size
        self._ends[slot] = self._written
        self._head += 1
        return True

    @staticmethod
    def _copy_channels(target, source, ref, mic):
        if source.shape[1] == 2 and ref == 0 and mic == 1:
            target[:] = source
        else:
            target[:, 0] = source[:, ref]
            target[:, 1] = source[:, mic]

    def get_nowait(self, scratch=None):
        if self._tail == self._head:
            raise queue.Empty
        slot = self._tail % self.maxsize
        end, epoch = self._ends[slot], self._epochs[slot]
        size = end - self._consumed
        result = np.empty((size, 2), np.float32) if scratch is None else scratch[:size]
        start = self._consumed % self.capacity
        first = min(size, self.capacity - start)
        result[:first] = self._samples[start:start + first]
        if first < size:
            result[first:] = self._samples[:size - first]
        self._consumed = end
        self._tail += 1
        return epoch, result

    def discard_pending(self):
        head = self._head
        if self._tail != head:
            self._consumed = self._ends[(head - 1) % self.maxsize]
            self._tail = head
