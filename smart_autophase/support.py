"""Build a shareable report from bounded, structured diagnostics."""

from collections.abc import Iterable, Mapping
import json
import platform

from smart_autophase.version import VERSION


def render_support_report(
    codes: Iterable[str],
    *,
    safe_audio: bool,
    state: str,
    counters: Mapping[str, int | float],
    last_stop_reason: str | None = None,
) -> str:
    return json.dumps({
        'schema': 1,
        'app': 'Smart AutoPhase EQ',
        'version': VERSION,
        'os': platform.system(),
        'os_release': platform.release(),
        'architecture': platform.machine(),
        'python': platform.python_version(),
        'safe_audio': safe_audio,
        'measurement_state': state,
        'audio_counters': dict(counters),
        'last_stop_reason': last_stop_reason,
        'notification_codes': list(codes)[-16:],
    }, ensure_ascii=False, indent=2) + '\n'
