import unittest

import audio as legacy_audio
import main as legacy_main
from smart_autophase import audio
from smart_autophase.ui import window


class PackageEntrypointTests(unittest.TestCase):
    def test_legacy_launcher_reuses_the_packaged_window(self):
        self.assertIs(legacy_main.Window, window.Window)
        self.assertIs(legacy_main.main, window.main)

    def test_legacy_audio_and_ui_share_the_audio_facade(self):
        self.assertIs(legacy_audio.AudioEngine, audio.AudioEngine)
        self.assertIs(legacy_audio.pink_noise, audio.pink_noise)
        self.assertIs(legacy_audio.sd, audio.sd)
        self.assertIs(window.AudioEngine, audio.AudioEngine)
        self.assertIs(window.sd, audio.sd)
