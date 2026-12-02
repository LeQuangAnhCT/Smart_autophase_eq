"""Version source for the application, installer and release tools."""

from collections.abc import Sequence
import sys

VERSION = '0.8.0'
RELEASE_PAGE = 'https://github.com/LeQuangAnhCT/Smart_autophase_eq/releases'


def safe_audio_requested(args: Sequence[str] | None = None) -> bool:
    arguments = sys.argv[1:] if args is None else args
    return '--safe-audio' in arguments or '--smoke-test' in arguments
