"""Hardware-free Qt harness with observable callback/thread exceptions."""
from contextlib import ExitStack
import os
import sys
import threading
import time
import traceback
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6 import QtCore as C, QtWidgets as Q
with patch.object(sys, 'argv', [*sys.argv, '--safe-audio']):
    from smart_autophase.ui.window import Window


class MemorySettings:
    def __init__(self):
        self.values = {'language': 'en'}

    def value(self, key, default=None):
        return self.values.get(key, default)

    def setValue(self, key, value):
        self.values[key] = value


class OffscreenCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = Q.QApplication.instance() or Q.QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.exceptions = []

        def exception_hook(kind, value, tb):
            self.exceptions.append(''.join(traceback.format_exception(kind, value, tb)))

        self.stack.enter_context(patch.object(sys, 'excepthook', exception_hook))
        self.stack.enter_context(patch.object(threading, 'excepthook',
            lambda args: exception_hook(args.exc_type, args.exc_value, args.exc_traceback)))
        self.stack.enter_context(patch('smart_autophase.ui.window.sd.query_devices', return_value=[]))
        self.stack.enter_context(patch('smart_autophase.ui.window.sd.query_hostapis', return_value=[]))
        self.stack.enter_context(patch('smart_autophase.ui.window.sd.InputStream', side_effect=AssertionError('Hardware stream forbidden')))
        self.stack.enter_context(patch('smart_autophase.ui.window.sd.Stream', side_effect=AssertionError('Hardware stream forbidden')))
        self.stack.enter_context(patch('smart_autophase.ui.language_ui.C.QSettings', return_value=MemorySettings()))
        # Fail instead of opening a modal dialog and hanging CI.
        self.warning = self.stack.enter_context(patch.object(Q.QMessageBox, 'warning', return_value=Q.QMessageBox.StandardButton.Ok))
        self.question = self.stack.enter_context(patch.object(Q.QMessageBox, 'question', return_value=Q.QMessageBox.StandardButton.No))
        self.stack.enter_context(patch('urllib.request.urlopen', side_effect=AssertionError('Network forbidden')))
        self.stack.enter_context(patch('subprocess.run', side_effect=AssertionError('Driver process forbidden')))
        self.w = Window()
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        with patch.object(Q.QMessageBox,'question',return_value=Q.QMessageBox.StandardButton.Yes):
            self.w.close()
        self.w.deleteLater()
        C.QCoreApplication.sendPostedEvents(None, C.QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.assertEqual(self.exceptions, [], '\n'.join(self.exceptions))

    def wait_for(self, predicate, timeout=15):
        # Poll observable state with a generous deadline; no arbitrary fixed
        # sleeps determine whether the demo has produced sufficient samples.
        deadline = time.monotonic()+timeout
        while True:
            self.app.processEvents()
            self.assertEqual(self.exceptions, [], '\n'.join(self.exceptions))
            if predicate():
                return
            if time.monotonic() >= deadline:
                self.fail('Timed out waiting for Demo/UI state')
            time.sleep(.005)

    def click(self, callback):
        button = Q.QPushButton()
        button.clicked.connect(callback)
        button.click()
        self.app.processEvents()
        self.assertEqual(self.exceptions, [], '\n'.join(self.exceptions))
