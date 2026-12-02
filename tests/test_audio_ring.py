import queue
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from smart_autophase.audio.audio_ring import AudioRing


class AudioRingTests(unittest.TestCase):
    def test_wrap_routes_channels_and_owns_driver_samples(self):
        ring = AudioRing(11)
        original = np.arange(32, dtype=np.float32).reshape(8, 4)
        self.assertTrue(ring.write(original, 0, 3, 1))
        self.assertEqual(ring.get_nowait()[0], 0)
        expected = original[:, [3, 1]].copy()
        self.assertTrue(ring.write(original, 3, 3, 1))
        original.fill(-1)
        scratch = np.empty((11, 2), np.float32)
        epoch, result = ring.get_nowait(scratch)
        self.assertEqual(epoch, 3)
        np.testing.assert_array_equal(result, expected)
        self.assertTrue(ring.empty())

    def test_full_ring_preserves_unread_samples_and_can_discard(self):
        ring = AudioRing(7, maxsize=2)
        block = np.ones((3, 2), np.float32)
        self.assertTrue(ring.write(block, 0))
        self.assertFalse(ring.write(np.zeros((5, 2), np.float32), 0))
        self.assertTrue(ring.write(block * 2, 1))
        self.assertFalse(ring.write(block[:1], 1))
        epoch, first = ring.get_nowait()
        self.assertEqual(epoch, 0)
        np.testing.assert_array_equal(first, block)
        ring.discard_pending()
        with self.assertRaises(queue.Empty):
            ring.get_nowait()
        self.assertTrue(ring.write(np.zeros((7, 2), np.float32), 2))
        self.assertEqual(ring.get_nowait()[0], 2)
        self.assertFalse(ring.write(np.zeros((8, 2), np.float32), 3))

    def test_producer_cannot_reuse_samples_mid_read(self):
        ring = AudioRing(4096, maxsize=4)
        original = np.full((4096, 2), 17, np.float32)
        self.assertTrue(ring.write(original, 2))
        copying, release = threading.Event(), threading.Event()

        class PausedScratch(np.ndarray):
            def __setitem__(self, key, value):
                copying.set()
                if not release.wait(3):
                    raise TimeoutError('Reader was never released')
                super().__setitem__(key, value)

        scratch = np.empty_like(original).view(PausedScratch)
        with ThreadPoolExecutor(1) as pool:
            reading = pool.submit(ring.get_nowait, scratch)
            try:
                self.assertTrue(copying.wait(3))
                self.assertFalse(ring.write(np.zeros_like(original), 3))
            finally:
                release.set()
            epoch, data = reading.result(timeout=3)
        self.assertEqual(epoch, 2)
        np.testing.assert_array_equal(data, original)
        self.assertTrue(ring.write(original, 3))
