import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6 import QtWidgets as Q
from ui_test_support import OffscreenCase
from smart_autophase.version import VERSION, safe_audio_requested


class ReleaseVersionTests(unittest.TestCase):
    def test_safe_audio_includes_demo_smoke(self):
        self.assertFalse(safe_audio_requested([]))
        self.assertTrue(safe_audio_requested(['--safe-audio']))
        self.assertTrue(safe_audio_requested(['--smoke-test']))

    def test_cli_prints_the_packaging_version(self):
        from smart_autophase.__main__ import run
        with patch.object(sys, 'argv', ['smart_autophase', '--version']), patch('builtins.print') as output:
            self.assertEqual(run(), 0)
        output.assert_called_once_with(VERSION)


class SupportWorkflowTests(OffscreenCase):
    def test_cancel_does_not_open_file_dialog_or_write_report(self):
        with patch.object(Q.QFileDialog, 'getSaveFileName') as chooser:
            self.click(self.w.export_support_report)
        self.question.assert_called_once()
        chooser.assert_not_called()

    def test_confirmed_export_matches_preview_and_omits_private_details(self):
        self.w.key.setText('private-credential')
        self.w.notices.redactor.register('private-credential')
        self.w.notify('THREAD_FAILURE', r'C:\Users\Private\secret-trace.npz key=private-credential')
        with TemporaryDirectory() as temp:
            destination = Path(temp) / 'report.json'
            self.question.return_value = Q.QMessageBox.StandardButton.Yes
            with patch.object(Q.QFileDialog, 'getSaveFileName', return_value=(str(destination), 'JSON')):
                self.click(self.w.export_support_report)
            saved = destination.read_text(encoding='utf-8')
        prompt = self.question.call_args.args[2]
        self.assertTrue(prompt.endswith(saved.strip()))
        self.assertNotIn('private-credential', prompt)
        self.assertNotIn('secret-trace', prompt)
        self.assertNotIn('Private', prompt)
        report = json.loads(saved)
        self.assertEqual(report['version'], VERSION)
        self.assertIn('THREAD_FAILURE', report['notification_codes'])
        self.assertIn('SUPPORT_EXPORTED', [notice.code for notice in self.w.notices.history])

    def test_release_page_opens_only_on_explicit_confirmation(self):
        with patch('smart_autophase.ui.window.G.QDesktopServices.openUrl', return_value=True) as browser:
            self.click(self.w.open_release_page)
            browser.assert_not_called()
            self.question.return_value = Q.QMessageBox.StandardButton.Yes
            self.click(self.w.open_release_page)
        self.assertEqual(browser.call_args.args[0].toString(),
                         'https://github.com/LeQuangAnhCT/Smart_autophase_eq/releases')
