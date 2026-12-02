"""Bilingual, redacted notifications. Never call from a PortAudio callback."""
from collections import deque
from dataclasses import dataclass
import logging
from pathlib import Path
import re
import sys
import threading
import traceback

from PySide6 import QtCore as C
from smart_autophase.ui.language_ui import MESSAGE_TEXTS, message_text
from smart_autophase.core.errors import AppError


class SecretRedactor(logging.Filter):
    def __init__(self):
        super().__init__()
        self._secrets = set()
        self._lock = threading.RLock()

    def register(self, secret):
        if secret:
            with self._lock:
                self._secrets.add(str(secret))

    def scrub(self, value):
        text = str(value)
        with self._lock:
            for secret in sorted(self._secrets, key=len, reverse=True):
                text = text.replace(secret, '[REDACTED]')
        text = re.sub(r'\bsk-[A-Za-z0-9_-]{8,}', '[REDACTED]', text)
        return re.sub(r'(?i)(Bearer\s+)\S+', r'\1[REDACTED]', text)

    def filter(self, record):
        message = record.getMessage()
        if record.exc_info:
            message += '\n'+''.join(traceback.format_exception(*record.exc_info))
        record.msg = self.scrub(message)
        record.args = ()
        record.exc_info = None
        record.exc_text = None
        if record.stack_info:
            record.stack_info = self.scrub(record.stack_info)
        return True


@dataclass(frozen=True)
class Notification:
    code: str
    level: str
    detail: str = ''
    modal: bool = False

    def text(self, language='vi', include_detail=True):
        message, action = message_text(self.code, language)
        return f'[{self.code}] {message}\n{action}'+(f'\n{self.detail}' if include_detail and self.detail else '')


class NotificationCenter(C.QObject):
    posted = C.Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.history = deque(maxlen=200)
        self.redactor = SecretRedactor()

    def publish(self, code, detail='', modal=False):
        entry = MESSAGE_TEXTS[code]
        notification = Notification(code, entry['level'], self.redactor.scrub(detail), modal)
        self.history.append(notification)
        logging.log(getattr(logging, notification.level), '%s', notification.text('en'))
        self.posted.emit(notification)
        return notification

    def protect_logs(self):
        for handler in logging.getLogger().handlers:
            handler.addFilter(self.redactor)


def install_exception_hooks(center, fault_path):
    """Return a restoration function for tests/embedding; install in entrypoint."""
    previous = (sys.excepthook, threading.excepthook)
    path = Path(fault_path)
    lock = threading.Lock()

    def report(code, kind, value, tb):
        if issubclass(kind, (KeyboardInterrupt, SystemExit)):
            return previous[0](kind, value, tb)
        detail = center.redactor.scrub(''.join(traceback.format_exception(kind, value, tb)))
        try:
            with lock:
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('a', encoding='utf-8') as handle:
                    handle.write(detail+'\n')
        except OSError:
            # Still deliver a usable error if the log directory is unavailable.
            logging.error('Could not write redacted fault log')
        center.publish(code, detail=detail, modal=True)

    sys.excepthook = lambda kind, value, tb: report('UNHANDLED', kind, value, tb)
    threading.excepthook = lambda args: report('THREAD_FAILURE', args.exc_type, args.exc_value, args.exc_traceback)

    def restore():
        sys.excepthook, threading.excepthook = previous
    return restore
