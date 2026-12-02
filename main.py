"""Compatibility launcher for batch files, PyInstaller and source runs."""

if __name__ == '__main__':
    from smart_autophase.__main__ import run
    raise SystemExit(run())
else:
    from smart_autophase.ui.window import Window, main
    __all__ = ['Window', 'main']
