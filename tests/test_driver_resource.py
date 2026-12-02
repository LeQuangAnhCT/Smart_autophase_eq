"""Characterize the Driver Manager subprocess call without launching PowerShell."""
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from smart_autophase.windows import drivers


class DriverResourceTests(unittest.TestCase):
    def test_driver_script_resolves_next_to_the_calling_module(self):
        reply = SimpleNamespace(returncode=0, stdout='[{"title":"Mock driver"}]', stderr='')
        with patch.object(drivers.sys, 'platform', 'win32'), \
                patch.object(drivers.subprocess, 'CREATE_NO_WINDOW', 0x08000000, create=True), \
                patch.object(drivers.subprocess, 'run', return_value=reply) as run:
            rows = drivers.windows_driver('download', {'id': 'mock-id', 'revision': '7'})
        args = run.call_args.args[0]
        script = Path(args[4])
        self.assertTrue(script.samefile(Path(drivers.__file__).with_name('drivers.ps1')))
        self.assertEqual(Path(args[0]).parts[-4:], ('System32','WindowsPowerShell','v1.0','powershell.exe'))
        self.assertEqual(args[1:4], ['-NoProfile', '-NonInteractive', '-File'])
        self.assertEqual(args[5:], ['-Mode', 'download', '-Id', 'mock-id', '-Revision', '7'])
        self.assertEqual(run.call_args.kwargs['timeout'], 900)
        self.assertEqual(rows, [{'title': 'Mock driver'}])
