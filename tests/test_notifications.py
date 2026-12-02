import io
import ast
import logging
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PySide6 import QtCore as C, QtWidgets as Q

from smart_autophase.ui.notifications import NotificationCenter, install_exception_hooks, SecretRedactor
from smart_autophase.ui.language_ui import MESSAGE_TEXTS, message_text
from smart_autophase.core.measurement_state import MeasurementState, Transport


class NotificationTests(unittest.TestCase):
    def test_literal_codes_used_by_production_are_declared(self):
        root=Path(__file__).resolve().parents[1]
        paths = [*root.glob('*.py'), *(root/'smart_autophase').rglob('*.py')]
        for path in paths:
            tree=ast.parse(path.read_text(encoding='utf-8-sig'))
            for node in ast.walk(tree):
                if not isinstance(node,ast.Call) or not node.args: continue
                name=getattr(node.func,'attr',getattr(node.func,'id',''))
                value=node.args[0]
                if name in ('notify','confirm','publish','AppError') and isinstance(value,ast.Constant) and isinstance(value.value,str):
                    self.assertIn(value.value,MESSAGE_TEXTS,f'{path.name}:{node.lineno}')

    @classmethod
    def setUpClass(cls):
        cls.app = Q.QApplication.instance() or Q.QApplication([])

    def test_all_codes_have_level_message_action_and_both_languages(self):
        center = NotificationCenter()
        for code, entry in MESSAGE_TEXTS.items():
            with self.subTest(code=code):
                self.assertIn(entry['level'], ('INFO', 'WARNING', 'ERROR', 'CRITICAL'))
                for language in ('vi', 'en'):
                    message, action = message_text(code, language)
                    self.assertTrue(message.strip())
                    self.assertTrue(action.strip())
                with patch('smart_autophase.ui.notifications.logging.log') as log:
                    notification = center.publish(code)
                    self.assertEqual(log.call_args.args[0],getattr(logging,entry['level']))
                self.assertEqual(notification.code, code)
                self.assertEqual(notification.level, entry['level'])

    def test_secret_filter_scrubs_formatted_args_and_exception_traceback(self):
        redactor = SecretRedactor()
        redactor.register('custom-private-key')
        output = io.StringIO()
        handler = logging.StreamHandler(output)
        handler.addFilter(redactor)
        logger = logging.getLogger('test.secret')
        logger.addHandler(handler)
        try:
            try:
                raise RuntimeError('Bearer custom-private-key sk-proj-abcdefgh123456789')
            except RuntimeError:
                logger.error('request %s', 'custom-private-key', exc_info=True)
        finally:
            logger.removeHandler(handler)
        self.assertNotIn('custom-private-key', output.getvalue())
        self.assertNotIn('sk-proj-abcdefgh123456789', output.getvalue())
        self.assertIn('RuntimeError', output.getvalue())

    def test_hooks_write_redacted_fault_log_and_emit_worker_error(self):
        center = NotificationCenter()
        center.redactor.register('private-api-key')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'fault.log'
            previous = (sys.excepthook, threading.excepthook)
            restore = install_exception_hooks(center, path)
            try:
                try:
                    raise RuntimeError('private-api-key')
                except RuntimeError:
                    kind, value, tb = sys.exc_info()
                    sys.excepthook(kind, value, tb)
                    threading.excepthook(SimpleNamespace(exc_type=kind, exc_value=value, exc_traceback=tb))
                self.assertEqual([n.code for n in center.history], ['UNHANDLED', 'THREAD_FAILURE'])
                self.assertNotIn('private-api-key', path.read_text(encoding='utf-8'))
                self.assertIn('RuntimeError', path.read_text(encoding='utf-8'))
            finally:
                restore()
            self.assertEqual((sys.excepthook, threading.excepthook), previous)

    def test_queue_delivery_to_gui_thread_and_bounded_history(self):
        center = NotificationCenter()
        received = []
        class Receiver(C.QObject):
            @C.Slot(object)
            def accept(self, notification):
                received.append((notification, C.QThread.currentThread()))
        receiver = Receiver()
        center.posted.connect(receiver.accept, C.Qt.ConnectionType.QueuedConnection)
        thread = threading.Thread(target=lambda: center.publish('DEVICE_LOST'))
        thread.start(); thread.join(3)
        self.assertFalse(thread.is_alive())
        self.app.processEvents()
        self.assertEqual(received[0][0].code, 'DEVICE_LOST')
        self.assertEqual(received[0][1], self.app.thread())
        for _ in range(210):
            center.publish('EQ_PREVIEW')
        self.assertEqual(len(center.history), 200)


class TransportTests(unittest.TestCase):
    def test_run_hold_capture_stop_and_fault_transitions(self):
        transport = Transport()
        for state in (MeasurementState.STARTING, MeasurementState.RUNNING,
                      MeasurementState.HOLD, MeasurementState.RUNNING,
                      MeasurementState.CAPTURING, MeasurementState.RUNNING,
                      MeasurementState.STOPPING, MeasurementState.IDLE):
            transport.enter(state)
            self.assertEqual(transport.state, state)
        transport.enter(MeasurementState.STARTING)
        transport.enter(MeasurementState.FAULT)
        with self.assertRaises(ValueError):
            transport.enter(MeasurementState.STARTING)

    def test_hold_is_forbidden_while_idle_and_offline_capture_can_return_idle(self):
        with self.assertRaises(ValueError):
            Transport().enter(MeasurementState.HOLD)
        transport=Transport()
        transport.enter(MeasurementState.CAPTURING)
        transport.enter(MeasurementState.IDLE)
