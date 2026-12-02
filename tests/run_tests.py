"""Run unittest safely, observing exceptions from Qt slots and worker threads.

Usage: python tests/run_tests.py [-p test_*.py]
No production imports precede selection of Safe Audio. Real audio streams,
network requests and driver subprocesses are forbidden during this test run.
"""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import sys
import threading
import traceback
import unittest
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-p', '--pattern', default='test_*.py')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(root/'tests'))
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    os.environ.pop('SD_ENABLE_ASIO', None)
    failures = []

    def hook(kind, value, tb):
        failures.append(''.join(traceback.format_exception(kind, value, tb)))

    with ExitStack() as stack:
        stack.enter_context(patch.object(sys, 'argv', ['unittest', '--safe-audio']))
        stack.enter_context(patch.object(sys, 'excepthook', hook))
        stack.enter_context(patch.object(threading, 'excepthook',
            lambda error: hook(error.exc_type, error.exc_value, error.exc_traceback)))
        from smart_autophase import audio
        for name in ('InputStream', 'Stream'):
            stack.enter_context(patch.object(audio.sd, name, side_effect=AssertionError('Real audio stream forbidden')))
        stack.enter_context(patch.object(audio.sd, 'query_devices', return_value=[]))
        stack.enter_context(patch.object(audio.sd, 'query_hostapis', return_value=[]))
        stack.enter_context(patch('urllib.request.urlopen', side_effect=AssertionError('Network forbidden')))
        stack.enter_context(patch('subprocess.run', side_effect=AssertionError('Driver process forbidden')))
        suite = unittest.defaultTestLoader.discover(str(root/'tests'), pattern=args.pattern)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    for failure in failures:
        print(failure, file=sys.stderr)
    return 0 if result.wasSuccessful() and not failures else 1


if __name__ == '__main__':
    sys.exit(main())
