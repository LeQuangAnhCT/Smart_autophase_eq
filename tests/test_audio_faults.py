"""Fault injection at the PortAudio boundary; never opens hardware streams."""
from contextlib import ExitStack
from types import SimpleNamespace
import time
import sys
import unittest
from unittest.mock import patch

import numpy as np

# Select the non-ASIO DLL before audio is imported during unittest discovery.
# Keep argv unchanged for callers (including direct unittest invocation).
with patch.object(sys, 'argv', [*sys.argv, '--safe-audio']):
    from smart_autophase.audio import AudioEngine, sd


class FakeStream:
    def __init__(self, **settings):
        self.callback = settings['callback']
        self.settings = settings
        self.samplerate = settings['samplerate']
        self.latency = settings['latency']
        self.closed = False
        self.aborted = False

    def start(self):
        pass

    def abort(self):
        self.aborted = True

    def close(self):
        self.closed = True


class AudioFaultTests(unittest.TestCase):
    def test_actual_stream_rate_mismatch_is_closed_and_reported(self):
        from smart_autophase.core.errors import AppError
        stream=FakeStream(callback=lambda *args:None,samplerate=44100,latency=.1)
        engine=AudioEngine(48000,4096)
        with patch('smart_autophase.audio.engine.sd.InputStream',return_value=stream):
            with self.assertRaises(AppError) as raised:
                engine.start(2)
        self.assertEqual(raised.exception.code,'SAMPLE_RATE_MISMATCH')
        self.assertTrue(stream.closed)
        self.assertEqual(engine._state,'closed')

    def test_unexpected_worker_failure_sets_safe_state_before_thread_hook(self):
        with patch('threading.excepthook') as hook:
            engine,stream=self.open_engine()
            engine.noise_gain=.1
            with patch.object(engine.rms_meter,'update',side_effect=OSError('RMS worker failure')):
                stream.callback(np.zeros((128,2),np.float32),128,None,False)
                self.assertTrue(engine.stop_event.wait(3))
                engine.thread.join(3)
            self.assertFalse(engine.thread.is_alive())
            hook.assert_called_once()
        self.assertEqual(engine.failure_code,'THREAD_FAILURE')
        self.assertEqual(engine.noise_gain,0)
        self.assertIsNone(engine.coherent_snapshot())

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.streams = []

        def open_stream(**settings):
            stream = FakeStream(**settings)
            self.streams.append(stream)
            return stream

        devices = {2: {'hostapi': 0, 'max_input_channels': 2, 'max_output_channels': 0},
                   5: {'hostapi': 0, 'max_input_channels': 0, 'max_output_channels': 2}}
        self.stack.enter_context(patch('smart_autophase.audio.engine.sd.query_devices', side_effect=lambda i: devices[i]))
        self.stack.enter_context(patch('smart_autophase.audio.engine.sd.query_hostapis', return_value={'name': 'Windows WASAPI'}))
        self.check_input = self.stack.enter_context(patch('smart_autophase.audio.engine.sd.check_input_settings'))
        self.check_output = self.stack.enter_context(patch('smart_autophase.audio.engine.sd.check_output_settings'))
        self.stack.enter_context(patch('smart_autophase.audio.engine.sd.WasapiSettings', create=True))
        self.stack.enter_context(patch('smart_autophase.audio.engine.sd.InputStream', side_effect=open_stream))
        self.stack.enter_context(patch('smart_autophase.audio.engine.sd.Stream', side_effect=open_stream))

    def open_engine(self, fs=48000, duplex=False):
        engine = AudioEngine(fs, 4096)
        self.addCleanup(engine.stop)
        engine.start(2, 0, 1, noise_output=1 if duplex else None,
                     output_device=5 if duplex else None)
        return engine, self.streams[-1]

    def wait_for(self, predicate, timeout=3):
        deadline = time.monotonic()+timeout
        while not predicate():
            if time.monotonic() >= deadline:
                self.fail('Mock audio worker did not reach the expected state')
            time.sleep(.002)

    def test_missing_device_fails_closed_without_a_stream(self):
        engine = AudioEngine(48000, 4096)
        with patch('smart_autophase.audio.engine.sd.query_devices', side_effect=OSError('device removed')):
            with self.assertRaisesRegex(OSError, 'device removed'):
                engine.start(2)
        self.assertTrue(engine.stop_event.is_set())
        self.assertEqual(engine._state, 'closed')
        self.assertEqual(self.streams, [])

    def test_unsupported_input_rate_is_rejected_before_open(self):
        engine = AudioEngine(12345, 4096)
        self.check_input.side_effect = ValueError('unsupported sample rate')
        with self.assertRaisesRegex(ValueError, 'sample rate'):
            engine.start(2)
        self.assertEqual(engine._state, 'closed')
        self.assertEqual(self.streams, [])

    def test_output_rate_mismatch_cleans_up_without_opening(self):
        engine = AudioEngine(48000, 4096)
        self.check_output.side_effect = ValueError('output sample rate mismatch')
        with self.assertRaisesRegex(ValueError, 'mismatch'):
            engine.start(2, noise_output=1, output_device=5)
        self.assertEqual(engine._state, 'closed')
        self.assertEqual(self.streams, [])

    def test_known_limitation_unusual_rate_is_delegated_to_driver(self):
        engine, stream = self.open_engine(fs=12345)
        self.assertEqual(stream.samplerate, 12345)
        self.assertEqual(engine.fs, 12345)

    def test_unplugged_stream_times_out_without_automatic_reopen(self):
        clock = SimpleNamespace(now=0.)
        with patch('smart_autophase.audio.engine.time', SimpleNamespace(monotonic=lambda: clock.now)):
            engine, stream = self.open_engine()
            clock.now = 6.
            self.assertTrue(engine.stop_event.wait(3), 'No-samples watchdog did not fire')
        self.assertIn('stopped receiving samples', engine.stream_error)
        self.assertIsNone(engine.coherent_snapshot())
        engine.stop()
        self.assertTrue(stream.closed)
        self.assertEqual(len(self.streams), 1)

    def test_input_gap_invalidates_capture_then_continuous_input_recovers(self):
        engine, stream = self.open_engine()
        rng = np.random.default_rng(17)

        def feed(count):
            for _ in range(count):
                x = rng.normal(0, .05, 1024).astype(np.float32)
                stream.callback(np.column_stack((x, x)), 1024, None, False)

        feed(20)
        self.wait_for(lambda: engine.coherent_snapshot() is not None)
        stream.callback(np.zeros((1024, 2), np.float32), 1024, None,
                        SimpleNamespace(input_overflow=True))
        self.assertIsNone(engine.coherent_snapshot())
        self.assertEqual(engine.input_gaps, 1)
        feed(20)
        self.wait_for(lambda: engine.coherent_snapshot() is not None)
        self.assertEqual(engine.latest_epoch, engine.input_epoch)
        self.assertGreater(np.median(engine.coherent_snapshot().coh), .999)

    def test_oversize_callback_marks_gap_without_publishing_partial_capture(self):
        engine, stream = self.open_engine()
        data = np.zeros((engine.blocks.capacity + 1, 2), np.float32)
        stream.callback(data, len(data), None, False)
        self.assertEqual((engine.queue_gaps, engine.dropped, engine.input_epoch), (1, 1, 1))
        self.assertTrue(engine.blocks.empty())
        self.assertFalse(engine.stop_event.is_set())

    def test_output_underrun_and_priming_do_not_invalidate_input_clock(self):
        engine, stream = self.open_engine(duplex=True)
        data = np.zeros((128, 2), np.float32)
        output = np.full_like(data, np.nan)
        stream.callback(data, output, 128, None,
                        SimpleNamespace(output_underflow=True, priming_output=True))
        self.assertEqual(engine.output_gaps, 0)
        stream.callback(data, output, 128, None, SimpleNamespace(output_underflow=True))
        self.assertEqual((engine.output_gaps, engine.input_gaps, engine.input_epoch), (1, 0, 0))
        self.assertTrue(np.all(output == 0))

    def test_callback_failure_mutes_output_and_aborts(self):
        engine, stream = self.open_engine(duplex=True)
        engine.noise_gain = .1
        output = np.full((128, 2), np.nan, np.float32)
        # Simulates an inaccessible driver input buffer, at the callback boundary.
        with patch.object(engine.blocks,'write',side_effect=OSError('input buffer removed')):
            with self.assertRaises(sd.CallbackAbort):
                stream.callback(np.zeros_like(output), output, 128, None, False)
        self.assertTrue(engine.stop_event.is_set())
        self.assertEqual(engine.noise_gain, 0)
        self.assertIn('input buffer removed', engine.callback_fault)
        self.assertTrue(np.all(output == 0))

    def test_slow_callback_counter_uses_buffer_budget_without_sleep(self):
        clock = SimpleNamespace(now=0.)
        with patch('smart_autophase.audio.engine.time', SimpleNamespace(monotonic=lambda: clock.now)):
            engine, stream = self.open_engine(duplex=True)
            write = engine.blocks.write

            def slow_write(*args, **kwargs):
                clock.now += .01
                return write(*args, **kwargs)

            data = np.zeros((128, 2), np.float32)
            with patch.object(engine.blocks,'write',side_effect=slow_write):
                stream.callback(data, np.empty_like(data), 128, None, False)
            self.assertEqual(engine.callback_slow, 1)
            self.assertAlmostEqual(engine.callback_max_ms, 10.)

    def test_repeated_open_close_uses_fresh_engines_and_never_reuses_stream(self):
        for _ in range(10):
            engine, stream = self.open_engine()
            engine.stop()
            engine.stop()
            self.assertTrue(stream.aborted and stream.closed)
            self.assertFalse(engine.thread.is_alive())
            with self.assertRaisesRegex(RuntimeError, 'single-use'):
                engine.start(2)
        self.assertEqual(len(self.streams), 10)


if __name__ == '__main__':
    unittest.main()
