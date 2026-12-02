"""Run Smart AutoPhase EQ with python -m smart_autophase."""

import sys

from smart_autophase.version import VERSION


def run() -> int:
    if sys.argv[1:] == ['--version']:
        if sys.stdout is not None:
            print(VERSION)
        return 0

    from smart_autophase.ui.window import main
    return main()

if __name__ == '__main__':
    raise SystemExit(run())
