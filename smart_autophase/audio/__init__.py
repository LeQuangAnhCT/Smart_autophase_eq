"""Public interface for audio acquisition and PortAudio access."""

__all__ = ['AudioEngine', 'pink_noise', 'sd']


def __getattr__(name):
    if name not in __all__:
        raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
    # PyInstaller imports packages to discover binaries. Wait for the
    # application to request the backend after command-line flags are set.
    from . import engine
    return getattr(engine, name)
