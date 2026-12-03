"""Fault injection at the PortAudio boundary; never opens hardware streams."""
from contextlib import ExitStack
from types import SimpleNamespace
import time
import sys
import threading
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
        self.events = []

    def start(self):
        self.events.append('start')

    def stop(self, ignore_errors=True):
        self.events.append('stop')

    def abort(self, ignore_errors=True):
        self.aborted = True
        self.events.append('abort')

    def close(self, ignore_errors=True):
        self.closed = True
        self.events.append('close')


class AudioFaultTests(unittest.TestCase):
    def test_validation_failure_preserves_playback_and_good_blocks_recover(self):
        engine, stream = self.open_engine(duplex=True)
        engine.noise_gain = .1
        rng = np.random.default_rng(13)
        good = rng.normal(0, .02, 1024).astype(np.float32)
        good = np.column_stack((good, good))
        output = np.empty_like(good)
        bad = good.copy()
        bad[0, 1] = np.nan
        stream.callback(bad, output, len(bad), None, False)
        self.wait_for(lambda: getattr(engine, 'dsp_errors', 0) == 1 or engine.stop_event.is_set())
        self.assertFalse(engine.stop_event.is_set())
        self.assertIsNone(engine.coherent_snapshot())
        for _ in range(20):
            stream.callback(good, output, len(good), None, False)
        self.assertGreater(float(np.max(np.abs(output[:, 1]))), .001)
        self.wait_for(lambda: engine.coherent_snapshot() is not None)
        self.assertEqual(engine.dsp_errors, 1)

    def test_consecutive_dsp_failures_request_classified_shutdown(self):
        with patch('smart_autophase.audio.engine.DSP_ERROR_LIMIT', 3, create=True):
            engine, stream = self.open_engine()
            bad = np.full((128, 2), np.nan, np.float32)
            for limit in (1, 2, 3):
                stream.callback(bad, 128, None, False)
                self.wait_for(lambda: getattr(engine, 'dsp_errors', 0) >= limit or engine.stop_event.is_set())
                if limit < 3:
                    self.assertFalse(engine.stop_event.is_set())
            self.assertTrue(engine.stop_event.wait(2))
            self.assertEqual(engine.dsp_errors, 3)
            self.assertEqual(engine.stop_reason, 'dsp_error_limit')

    def test_fade_is_sample_continuous_and_completes_before_native_stop(self):
        with patch('smart_autophase.audio.engine.pink_noise', return_value=np.ones(4096, np.float32)):
            engine, stream = self.open_engine(duplex=True)
        engine.noise_gain = .316
        data = np.zeros((2048, 2), np.float32)
        output = np.empty_like(data)
        stream.callback(data, output, len(data), None, False)
        values = [float(output[-1, 1])]
        stopper = threading.Thread(target=engine.stop)
        stopper.start()
        self.wait_for(lambda: engine.noise_gain == 0.)
        for size in (137, 251, 512, 701):
            stream.callback(data[:size], output[:size], size, None, False)
            values.extend(output[:size, 1].tolist())
        stopper.join(3)
        self.assertFalse(stopper.is_alive())
        self.assertLess(float(np.max(np.abs(np.diff(values)))), .001)
        self.assertEqual(values[-1], 0.)
        self.assertEqual(stream.events, ['start', 'stop', 'close'])
        engine.stop()
        self.assertEqual(stream.events, ['start', 'stop', 'close'])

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

    def test_unexpected_rms_error_is_a_recoverable_measurement_failure(self):
        engine,stream=self.open_engine()
        with patch.object(engine.rms_meter,'update',side_effect=OSError('RMS worker failure')):
            stream.callback(np.zeros((128,2),np.float32),128,None,False)
            self.wait_for(lambda: engine.dsp_errors == 1)
        self.assertTrue(engine.thread.is_alive())
        self.assertIsNone(engine.failure_code)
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
        self.assertEqual(engine.stop_reason, 'device_stall')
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

    def test_callback_input_loss_fades_while_output_is_still_writable(self):
        with patch('smart_autophase.audio.engine.pink_noise', return_value=np.ones(4096,np.float32)):
            engine, stream = self.open_engine(duplex=True)
        engine.noise_gain = .1
        output = np.empty((2048, 2), np.float32)
        data = np.zeros_like(output)
        with patch.object(engine.blocks,'write',side_effect=OSError('input buffer removed')):
            stream.callback(data, output, len(data), None, False)
        first = output[-1, 1]
        self.assertGreater(first,0)
        self.assertFalse(engine.stop_event.is_set())
        stream.callback(data, output, len(data), None, False)
        self.assertLess(abs(output[0,1]-first),.001)
        self.assertTrue(engine.stop_event.wait(3))
        self.assertEqual(engine.noise_gain, 0)
        self.assertEqual(engine.stop_reason,'callback_abort')
        self.assertEqual(engine.callback_fault,'OSError')
        self.assertEqual(output[-1,1],0)

    def test_unwritable_output_aborts_and_reports_device_fault(self):
        engine,stream=self.open_engine(duplex=True)
        output=np.zeros((128,2),np.float32)
        output.setflags(write=False)
        with self.assertRaises(sd.CallbackAbort):
            stream.callback(np.zeros_like(output),output,len(output),None,False)
        self.assertTrue(engine.stop_event.wait(3))
        self.assertEqual(engine.stop_reason,'callback_abort')
        self.assertGreaterEqual(engine.callback_errors,1)

    def test_native_stop_timeout_does_not_call_abort_concurrently(self):
        engine,stream=self.open_engine()
        entered=threading.Event()
        release=threading.Event()
        original=stream.stop

        def blocked_stop(ignore_errors=True):
            original(ignore_errors=ignore_errors)
            entered.set()
            release.wait(2)

        with (
            patch.object(stream,'stop',side_effect=blocked_stop),
            patch('smart_autophase.audio.engine.NATIVE_STOP_WAIT_SECONDS',.03),
        ):
            try:
                with self.assertRaisesRegex(ValueError,'AUDIO_STOP_PENDING'):
                    engine.stop()
                self.assertTrue(entered.is_set())
                self.assertEqual(stream.events,['start','stop'])
                self.assertFalse(engine.shutdown_finished.is_set())
            finally:
                release.set()
            self.assertTrue(engine.shutdown_finished.wait(2))
        self.assertEqual(stream.events,['start','stop','abort','close'])
        engine.stop()

    def test_driver_gaps_do_not_mute_active_output(self):
        with patch('smart_autophase.audio.engine.pink_noise',return_value=np.ones(4096,np.float32)):
            engine,stream=self.open_engine(duplex=True)
        engine.noise_gain=.1
        data=np.zeros((2048,2),np.float32)
        output=np.empty_like(data)
        stream.callback(data,output,len(data),None,False)
        stream.callback(data,output,len(data),None,SimpleNamespace(input_overflow=True))
        np.testing.assert_allclose(output[:,1],.1,atol=1e-6)
        stream.callback(data,output,len(data),None,SimpleNamespace(output_underflow=True))
        np.testing.assert_allclose(output[:,1],.1,atol=1e-6)
        self.assertFalse(engine.stop_event.is_set())
        self.assertEqual((engine.input_gaps,engine.output_gaps),(1,1))

    def test_shutdown_log_carries_cause_and_counters_without_exception_details(self):
        with self.assertLogs('smart_autophase.audio.engine','INFO') as logged:
            engine,stream=self.open_engine()
            with patch.object(engine.rms_meter,'update',
                              side_effect=sd.PortAudioError('C:/Users/Private/driver.txt secret=key')):
                stream.callback(np.zeros((128,2),np.float32),128,None,False)
                self.assertTrue(engine.shutdown_finished.wait(2))
        self.assertEqual(engine.stop_reason,'device_error')
        text='\n'.join(logged.output)
        for field in ('reason=device_error','stack=','input_gaps','output_gaps',
                      'queue_gaps','callback_max_ms','callback_slow','queue_depth'):
            self.assertIn(field,text)
        self.assertNotIn('Private',text)
        self.assertNotIn('secret=key',text)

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
            self.assertEqual(stream.events,['start','stop','close'])
            self.assertFalse(engine.thread.is_alive())
            with self.assertRaisesRegex(RuntimeError, 'single-use'):
                engine.start(2)
        self.assertEqual(len(self.streams), 10)


if __name__ == '__main__':
    unittest.main()
