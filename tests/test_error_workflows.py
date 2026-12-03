"""User-facing error/consent paths through real UI actions and mocked ports."""
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PySide6 import QtWidgets as Q

from smart_autophase.advisor import analysis as advisor
from smart_autophase.audio import AudioEngine
from smart_autophase.core.cross_import import load_captures
from test_audio_faults import FakeStream
from ui_test_support import OffscreenCase


class ErrorWorkflowTests(OffscreenCase):
    def codes(self):
        return [notice.code for notice in self.w.notices.history]

    def capture_trace(self):
        trace=advisor.synthetic_case('Monitor / reflected response')[0]
        self.w.add_trace(trace)
        self.w.list.setCurrentRow(0)
        return trace

    def test_missing_device_and_invalid_state_have_actionable_codes(self):
        self.w.start(False)
        self.assertEqual(self.codes()[-1],'NO_DEVICE')
        self.w.capture()
        self.assertEqual(self.codes()[-1],'LOW_COHERENCE')
        self.w.audio_command('find')
        self.assertEqual(self.codes()[-1],'WRONG_STATE')

    def test_capture_buttons_follow_explicit_hold_and_capture_states(self):
        self.w.demo_btn.click()
        self.assertTrue(self.w.capture_btn.isEnabled())
        self.w.hold_btn.click()
        self.assertFalse(self.w.capture_btn.isEnabled())
        self.assertEqual(self.w.transport.state,'hold')
        self.w.capture()
        self.assertEqual(self.codes()[-1],'WRONG_STATE')
        self.w.hold_btn.click()
        self.assertEqual(self.w.transport.state,'running')
        self.w.stop_btn.click()
        self.assertEqual(self.w.transport.state,'idle')

    def test_health_events_are_nonmodal_and_deduplicated(self):
        engine=AudioEngine(48000,4096)
        self.w.poll_health(engine)
        self.w.poll_health(engine)
        self.assertEqual(self.codes().count('WEAK_SIGNAL'),1)
        engine.clipping=True
        self.w.poll_health(engine)
        self.assertIn('CLIPPING',self.codes())
        engine.clipping=False; engine.levels=(-20,-20)
        trace=advisor.synthetic_case('Full + Sub / aligned')[0]
        trace.coh[:]=.2
        engine.latest=trace; engine.frames=8; engine.latest_epoch=engine.input_epoch
        self.w.poll_health(engine)
        self.assertIn('LOW_COHERENCE',self.codes())
        engine.input_gaps=engine.output_gaps=engine.queue_gaps=1
        self.w.poll_health(engine)
        engine.input_gaps=engine.output_gaps=engine.queue_gaps=2
        self.w.poll_health(engine)
        for code in ('INPUT_GAP','OUTPUT_UNDERRUN','QUEUE_GAP'):
            self.assertEqual(self.codes().count(code),1)
        self.app.processEvents()
        self.assertFalse(self.warning.called)

    def test_dirty_exit_can_be_cancelled_without_closing_the_window(self):
        self.capture_trace()
        self.assertTrue(self.w.dirty)
        self.assertFalse(self.w.close())
        self.assertTrue(self.w.isVisible())
        self.assertFalse(getattr(self.w,'closing',False))
        self.assertEqual(self.codes()[-1],'EXIT_UNSAVED')

    def test_active_exit_can_be_cancelled_without_stopping_audio(self):
        self.w.demo_btn.click()
        engine=self.w.engine
        self.assertFalse(self.w.close())
        self.assertIs(self.w.engine,engine)
        self.assertFalse(engine.stop_event.is_set())
        self.assertEqual(self.codes()[-1],'EXIT_ACTIVE')
        self.w.stop_btn.click()

    def test_active_unsaved_exit_uses_combined_warning(self):
        self.w.demo_btn.click()
        self.capture_trace()
        self.assertFalse(self.w.close())
        self.assertEqual(self.codes()[-1],'EXIT_ACTIVE_UNSAVED')
        self.assertIsNotNone(self.w.engine)
        self.w.stop_btn.click()

    def test_offline_capture_disables_start_until_naming_finishes(self):
        self.w.live=advisor.synthetic_case('Full + Sub / aligned')[0]
        self.w.demo=True
        def name_capture(*args,**kwargs):
            self.assertEqual(self.w.transport.state,'capturing')
            self.assertFalse(self.w.run_btn.isEnabled())
            self.assertFalse(self.w.capture_btn.isEnabled())
            self.w.start(True)
            self.assertIsNone(self.w.engine)
            return 'Frozen offline capture',True
        with patch.object(Q.QInputDialog,'getText',side_effect=name_capture):
            self.w.capture()
        self.assertEqual(self.w.transport.state,'idle')
        self.assertTrue(self.w.traces[0].synthetic)

    def test_negative_delay_warns_without_changing_compensation(self):
        self.w.demo_btn.click()
        engine=self.w.engine
        engine.results.put(('negative_delay',(-480,.9)))
        self.w.tick()
        self.app.processEvents()
        self.assertIn('NEGATIVE_DELAY',self.codes())
        self.assertEqual(engine.dsp.delay,0)
        self.w.stop_btn.click()

    def test_invalid_project_preserves_unsaved_session(self):
        trace=self.capture_trace()
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'bad.npz'
            path.write_bytes(b'corrupt project')
            with patch.object(Q.QFileDialog,'getOpenFileName',return_value=(str(path),'')):
                self.w.load()
        self.assertIs(self.w.traces[0],trace)
        self.assertTrue(self.w.dirty)
        self.assertEqual(self.codes()[-1],'FILE_INVALID')

    def test_csv_export_preserves_synthetic_and_unknown_sources_are_blocked(self):
        trace=self.capture_trace()
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'synth.csv'
            with patch.object(Q.QFileDialog,'getSaveFileName',return_value=(str(path),'')):
                self.w.export()
            loaded=load_captures(path)[0]
            self.assertTrue(loaded.synthetic)
            self.assertTrue(loaded.source_known)
            self.assertEqual(loaded.role,trace.role)

    def test_api_consent_lists_data_and_no_does_not_send(self):
        self.capture_trace()
        self.w.key.setText('private-test-key')
        with patch('smart_autophase.advisor.ai.urllib.request.urlopen') as send:
            self.w.ai_analysis()
            send.assert_not_called()
        self.assertFalse(self.w.busy)
        text=self.question.call_args.args[2]
        for word in ('names','roles','SYNTH','sample rates','delays','coherence','environment','PEQ','No raw audio'):
            self.assertIn(word,text)
        self.assertNotIn('private-test-key',text)
        self.assertEqual(self.codes()[-1],'API_CONSENT')

    def test_api_failure_is_reported_without_exposing_key(self):
        import urllib.error
        self.capture_trace()
        self.w.key.setText('private-test-key')
        self.question.return_value=Q.QMessageBox.StandardButton.Yes
        with patch('smart_autophase.advisor.ai.urllib.request.urlopen',side_effect=urllib.error.URLError('private-test-key')):
            self.w.ai_analysis()
            self.wait_for(lambda:not self.w.busy)
        self.assertIn('API_NETWORK',self.codes())
        self.app.processEvents()
        self.assertNotIn('private-test-key',self.w.notification_label.text())
        self.assertNotIn('private-test-key',self.w.report.toPlainText())

    def test_notifications_follow_language_toggle(self):
        self.w.notify('FILE_VERSION')
        self.app.processEvents()
        self.assertIn('unsupported',self.w.notification_label.text())
        self.w.language_button.click()
        self.app.processEvents()
        self.assertIn('chưa được hỗ trợ',self.w.notification_label.text())

    def test_pink_noise_needs_explicit_consent_and_keeps_gain_limit(self):
        host='Windows WASAPI'
        self.w.input_rows=[(2,2,0,host,'USB Audio CODEC',False)]
        self.w.output_rows=[(5,2,host,'USB Audio CODEC',False)]
        self.w.device.addItem('Mock WASAPI',(2,2,0,host)); self.w.device.setCurrentIndex(0)
        devices={2:dict(hostapi=0,max_input_channels=2,max_output_channels=0),
                 5:dict(hostapi=0,max_input_channels=0,max_output_channels=2)}
        with patch('smart_autophase.ui.window.sd.query_devices',side_effect=lambda i:devices[i]), \
             patch('smart_autophase.ui.window.sd.query_hostapis',return_value={'name':host}), \
             patch('smart_autophase.ui.window.sd.check_input_settings'),patch('smart_autophase.ui.window.sd.check_output_settings'), \
             patch('smart_autophase.ui.window.sd.WasapiSettings',create=True),patch('smart_autophase.ui.window.sd.Stream',side_effect=FakeStream):
            self.w.start(False)
            self.assertIsNotNone(self.w.engine)
            self.assertEqual(self.w.engine.noise_gain,0)
            self.w.noise_play.click()  # No is the default.
            self.assertFalse(self.w.noise_play.isChecked())
            self.assertEqual(self.w.engine.noise_gain,0)
            self.question.return_value=Q.QMessageBox.StandardButton.Yes
            self.w.noise_play.click()
            self.assertTrue(self.w.noise_play.isChecked())
            self.assertLessEqual(self.w.engine.noise_gain,10**(-10/20))
            calls=self.question.call_count
            self.w.noise_level.setValue(-20)
            self.assertEqual(self.question.call_count,calls)
            self.w.noise_play.click()
            self.assertEqual(self.w.engine.noise_gain,0)
            self.w.stop()
            self.wait_for(lambda: self.w.audio_state=='idle')
        self.assertEqual(self.codes().count('NOISE_CONFIRM'),2)

    def test_eq_preview_disclaimer_and_untrusted_data(self):
        trace=self.capture_trace()
        self.w.auto_eq()
        self.assertIn('EQ_PREVIEW',self.codes())
        trace.coh[:]=.1
        self.w.auto_eq()
        self.assertEqual(self.codes()[-1],'EQ_UNTRUSTED')
        self.assertEqual(self.w.filters,[])
