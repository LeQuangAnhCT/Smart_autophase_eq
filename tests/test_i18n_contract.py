"""Validate bilingual entries and reject missing literal widget translations.

The inventory covers literal widget text, setText, err/fail and button calls in
window.py and cross_wizard.py. Dynamic f-strings, loop-built labels, model names
and remote AI prose are NOT a complete message-key inventory. Stage 2 requires
zero missing entries in this scan; structured notifications have separate
catalog coverage in test_notifications.py. The v0.7.5 fixture is historical.
"""
import ast
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from smart_autophase.ui.language_ui import LanguageUI, REVERSE, TRANSLATIONS
from ui_test_support import OffscreenCase

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT/'smart_autophase'/'ui'
MISSING = Path(__file__).with_name('fixtures')/'i18n_missing_v075.json'


def missing_literals():
    missing = {}
    for name in ('window.py', 'cross_wizard.py'):
        tree = ast.parse((UI/name).read_text(encoding='utf-8-sig'))
        messages = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            method = getattr(node.func, 'attr', '')
            index = 1 if method == 'button' else 0
            if method not in {'QLabel', 'QPushButton', 'QCheckBox', 'setText', 'err', 'fail', 'button'}:
                continue
            if len(node.args) <= index:
                continue
            value = node.args[index]
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                text = value.value
                if any(char.isalpha() for char in text) and text not in TRANSLATIONS and text not in REVERSE:
                    messages.add(text)
        missing[name] = sorted(messages)
    return missing


class TranslationTableTests(unittest.TestCase):
    def test_every_declared_key_has_nonempty_vi_and_en(self):
        for english, vietnamese in TRANSLATIONS.items():
            with self.subTest(english=english):
                self.assertTrue(english.strip())
                self.assertTrue(vietnamese.strip())
                self.assertEqual(LanguageUI.tr_text(SimpleNamespace(vi=True), english), vietnamese)
                self.assertEqual(LanguageUI.tr_text(SimpleNamespace(vi=False), vietnamese), english)

    def test_reverse_translation_has_no_collisions(self):
        aliases = {}
        for english, vietnamese in TRANSLATIONS.items():
            aliases.setdefault(vietnamese, []).append(english)
        duplicates = {key: values for key, values in aliases.items() if len(values)>1}
        self.assertEqual(duplicates, {})

    def test_no_duplicate_source_keys_are_silently_overwritten(self):
        tree = ast.parse((UI/'language_ui.py').read_text(encoding='utf-8-sig'))
        assignment = next(n for n in tree.body if isinstance(n, ast.Assign)
                          and any(isinstance(t, ast.Name) and t.id == 'TRANSLATIONS' for t in n.targets))
        keys = [ast.literal_eval(key) for key in assignment.value.keys]
        self.assertEqual(len(keys), len(set(keys)))

    def test_known_untranslated_literals_do_not_grow_unnoticed(self):
        self.assertEqual(missing_literals(), {'window.py': [], 'cross_wizard.py': []})


class LanguageToggleTests(OffscreenCase):
    def test_language_toggle_preserves_measurement_identifiers_and_numeric_controls(self):
        controls = (self.w.role, self.w.environment, self.w.fs, self.w.n)
        before = [control.currentText() for control in controls]
        self.assertEqual(self.w.run_btn.text(), 'Start')
        self.w.language_button.click()
        self.app.processEvents()
        self.assertEqual(self.w.run_btn.text(), 'Bắt đầu')
        self.assertEqual([control.currentText() for control in controls], before)
        self.w.language_button.click()
        self.app.processEvents()
        self.assertEqual(self.w.run_btn.text(), 'Start')
        self.assertEqual([control.currentText() for control in controls], before)


if __name__ == '__main__':
    if sys.argv[1:] == ['--write-missing-baseline']:
        MISSING.parent.mkdir(exist_ok=True)
        MISSING.write_text(json.dumps({
            'baseline_commit': '89f9e79',
            'note': 'Known gaps, not approval of untranslated UI. Remove these in stage 2.',
            'missing_literals': missing_literals(),
        }, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
        print(f'Wrote {MISSING}; review gaps before committing.')
    else:
        unittest.main()
