"""Window recovery and renderer checks with a fake Windows input stream."""

import json
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PySide6 import QtWidgets as Q

from test_audio_faults import FakeStream
from test_low_coherence import pink_room_measurement
from ui_test_support import OffscreenCase


class AudioUIRecoveryTests(OffscreenCase):
    def test_three_consecutive_close_errors_lock_after_cooldowns(self):
        window = self.w
        clock = SimpleNamespace(now=100.)
        host = 'Windows WASAPI'
        device = {'hostapi':0, 'max_input_channels':2, 'max_output_channels':0}
        streams = []
        failures = iter((True, False, True, True, True))

        def open_stream(**settings):
            stream = FakeStream(**settings)
            streams.append(stream)
            if next(failures):
                def close_failed(ignore_errors=True):
                    stream.events.append('close')
                    raise OSError('mock close failed')
                stream.close = close_failed
            return stream

        window.device.addItem('Mock Windows input',(2,2,0,host))
        window.device.setCurrentIndex(0)
        with (
            patch('smart_autophase.ui.window.time',SimpleNamespace(monotonic=lambda:clock.now)),
            patch('smart_autophase.ui.window.sd.query_devices',return_value=device),
            patch('smart_autophase.ui.window.sd.query_hostapis',return_value={'name':host}),
            patch('smart_autophase.ui.window.sd.check_input_settings'),
            patch('smart_autophase.ui.window.sd.InputStream',side_effect=open_stream),
        ):
            for expected in (1, 0, 1, 2, 3):
                window.start(False)
                self.assertIsNotNone(window.engine)
                window.stop()
                self.wait_for(lambda: window.audio_state=='idle')
                self.assertEqual(window.shutdown_failures,expected)
                self.assertEqual(window.audio_fault,expected==3)
                self.assertFalse(window.run_btn.isEnabled())
                window.start(False)
                self.assertIsNone(window.engine)
                clock.now=window.restart_after+.1
                window.last_device_scan=clock.now
                window.tick()
                self.assertEqual(window.run_btn.isEnabled(),expected<3)
        self.assertEqual(len(streams),5)
        self.assertTrue(all(s.events==['start','stop','close'] for s in streams))
        with TemporaryDirectory() as directory:
            report = Path(directory)/'support.json'
            self.question.return_value=Q.QMessageBox.StandardButton.Yes
            with patch.object(Q.QFileDialog,'getSaveFileName',return_value=(str(report),'JSON')):
                window.export_support_report()
            support=json.loads(report.read_text(encoding='utf-8'))
        self.assertEqual(support['last_stop_reason'],'user_stop')
        self.assertEqual(support['audio_counters']['shutdown_errors'],1)
        self.assertIn('AUDIO_STOP_LIMIT',support['notification_codes'])

    def test_native_stop_can_block_without_blocking_qt(self):
        window=self.w
        host='Windows WASAPI'
        device={'hostapi':0,'max_input_channels':2,'max_output_channels':0}
        entered=threading.Event()
        release=threading.Event()
        def open_stream(**settings):
            stream=FakeStream(**settings)
            def slow_stop(ignore_errors=True):
                stream.events.append('stop')
                entered.set()
                if not release.wait(5):
                    raise RuntimeError('test failed to release stop')
            stream.stop=slow_stop
            return stream
        window.device.addItem('Mock Windows input',(2,2,0,host))
        window.device.setCurrentIndex(0)
        with (
            patch('smart_autophase.ui.window.sd.query_devices',return_value=device),
            patch('smart_autophase.ui.window.sd.query_hostapis',return_value={'name':host}),
            patch('smart_autophase.ui.window.sd.check_input_settings'),
            patch('smart_autophase.ui.window.sd.InputStream',side_effect=open_stream),
        ):
            window.start(False)
            engine=window.engine
            self.assertIsNotNone(engine)
            try:
                window.stop()
                self.wait_for(entered.is_set)
                self.assertEqual(window.audio_state,'stopping')
                self.assertFalse(window.run_btn.isEnabled())
                self.assertEqual(engine.noise_gain,0.)
                window.start(False)
                self.assertIs(window.engine,engine)
                window.tick()
                self.assertFalse(engine.shutdown_finished.is_set())
            finally:
                release.set()
                self.wait_for(lambda: window.audio_state=='idle')
            self.assertTrue(engine.shutdown_finished.is_set())
            self.assertIsNone(window.engine)

    def test_generator_keeps_full_unsmoothed_frequency_grid(self):
        _,trace=pink_room_measurement()
        window=self.w
        window.stable_display.setChecked(False)
        window.smoothing['mag'].setCurrentIndex(window.smoothing['mag'].findData(0))
        window.live=trace
        window.engine=SimpleNamespace(noise_gain=.2,input_epoch=0,frames=8)
        try:
            window.redraw(live_only=True)
            actual,_=window.curves['live','mag'].getOriginalDataset()
            np.testing.assert_array_equal(actual,trace.f[trace.f>0])
        finally:
            window.engine=None

    def test_pink_measurement_reaches_bright_and_dim_plot_items(self):
        _,trace=pink_room_measurement()
        window=self.w
        window.stable_display.setChecked(False)
        for kind in ('mag','phase'):
            window.smoothing[kind].setCurrentIndex(window.smoothing[kind].findData(0))
        window.live=trace
        window.plot_coherence.setValue(60)
        window.clarity.setValue(0)
        window.redraw(live_only=True)
        bright=window.curves['live','mag']
        before=np.isfinite(bright.getOriginalDataset()[1]).sum()
        window.clarity.setValue(100)
        dim=window.curves['live','mag','dim']
        self.assertGreater(np.isfinite(dim.getOriginalDataset()[1]).sum(),100)
        window.plot_coherence.setValue(1)
        self.assertGreater(np.isfinite(bright.getOriginalDataset()[1]).sum(),before)
