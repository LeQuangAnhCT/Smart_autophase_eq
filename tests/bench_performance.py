"""Reproducible offscreen benchmark with mocked PortAudio, no hardware output."""
import argparse
from contextlib import ExitStack
import ctypes
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import sys
from time import perf_counter_ns
from types import SimpleNamespace
from unittest.mock import patch

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from scipy import fft
from PySide6 import QtGui
from ui_test_support import OffscreenCase
from test_audio_faults import AudioFaultTests
from smart_autophase.audio import AudioEngine
from smart_autophase.core.dsp import Analyzer, Trace


def timings(fn, repetitions, warmup=10):
    for i in range(warmup):
        fn(i)
    samples = []
    for i in range(repetitions):
        start = perf_counter_ns()
        fn(i)
        samples.append((perf_counter_ns() - start) / 1e6)
    return dict(p50_ms=float(np.median(samples)),
                p95_ms=float(np.percentile(samples, 95)),
                p99_ms=float(np.percentile(samples, 99)), max_ms=max(samples),
                samples=repetitions)


def callback_benchmark(fs, frames, repetitions, duplex):
    case = AudioFaultTests()
    case.setUp()
    engine = AudioEngine(fs, 4096)
    try:
        with patch.object(engine, '_worker_guard'):
            engine.start(2, noise_output=1 if duplex else None,
                         output_device=5 if duplex else None)
        callback = case.streams[-1].callback
        data = np.zeros((frames, 2), np.float32)
        output = np.empty_like(data)
        samples = []
        for i in range(repetitions + 20):
            # Change the target every callback to exercise the gain ramp.
            engine.noise_gain = .04 if i % 2 else .12
            start = perf_counter_ns()
            if duplex:
                callback(data, output, frames, None, False)
            else:
                callback(data, frames, None, False)
            elapsed = (perf_counter_ns() - start) / 1e6
            engine.blocks.get_nowait()
            if i >= 20:
                samples.append(elapsed)
        return dict(p50_ms=float(np.median(samples)), p95_ms=float(np.percentile(samples, 95)),
                    p99_ms=float(np.percentile(samples, 99)), max_ms=max(samples),
                    budget_ms=250 * frames / fs, samples=repetitions,
                    queue_gaps=engine.queue_gaps)
    finally:
        engine.stop()
        case.doCleanups()


def dsp_benchmark(fs, size, repetitions):
    analyzer = Analyzer(fs, size)
    rng = np.random.default_rng(71)
    blocks = rng.normal(0, .07, (8, size // 2, 2)).astype(np.float32)
    blocks[:, :, 1] = .7 * blocks[:, :, 0] + .005 * blocks[:, :, 1]
    result = timings(lambda i: analyzer.push(blocks[i % len(blocks)]), repetitions)
    calls = []

    def measure(transform):
        def wrapped(*args, **kwargs):
            start = perf_counter_ns()
            value = transform(*args, **kwargs)
            calls.append(perf_counter_ns() - start)
            return value
        return wrapped

    with ExitStack() as stack:
        for module in (np.fft, fft):
            stack.enter_context(patch.object(module, 'rfft', measure(module.rfft)))
        for i in range(40):
            analyzer.push(blocks[i % len(blocks)])
    assert len(calls) in (40, 80), 'Unexpected FFT calls per analyzer frame'
    ms = np.asarray(calls).reshape(40, -1).sum(axis=1) / 1e6
    result['fft_pair_p50_ms'] = float(np.median(ms))
    result['fft_pair_p95_ms'] = float(np.percentile(ms, 95))
    return result, analyzer.push(blocks[0])


def display_benchmark(trace, repetitions):
    OffscreenCase.setUpClass()
    case = OffscreenCase()
    case.setUp()
    try:
        window = case.w
        window.resize(1280, 800)
        window.stable_display.setChecked(False)
        for kind in ('mag', 'phase'):
            box = window.smoothing[kind]
            index = box.findData(12)
            assert index >= 0
            box.setCurrentIndex(index)
        for number in range(4):
            window.add_trace(trace.clone(f'Bench {number}', '#77cb6b'))
        traces = [trace.clone('Live', trace.color) for _ in range(8)]
        for i, item in enumerate(traces):
            item.mag[:] += .1 * i
        image = QtGui.QImage(window.size(), QtGui.QImage.Format.Format_RGB32)

        def draw(i):
            window.live = traces[i % len(traces)]
            window.redraw(live_only=True)
            # Force QWidget painting into an image so offscreen platform
            # delivery and monitor refresh rate do not define throughput.
            window.render(image)

        result = timings(draw, repetitions, warmup=5)
        result['median_frame_throughput_fps'] = 1000 / result['p50_ms']
        result['viewport'] = [image.width(), image.height()]
        return result
    finally:
        case.tearDown()
        case.doCleanups()


def generator_display_benchmark(bands, repetitions=48):
    """Finite live traces with many visible low-coherence bins, no hardware."""
    OffscreenCase.setUpClass()
    case = OffscreenCase()
    case.setUp()
    window = case.w
    try:
        window.resize(1280, 800)
        window.timer.stop()
        window.render_timer.stop()
        for kind in ('mag', 'phase'):
            window.smoothing[kind].setCurrentIndex(window.smoothing[kind].findData(bands))
        window.plot_coherence.setValue(60)
        window.clarity.setValue(75)
        window.engine = SimpleNamespace(noise_gain=.2, output_gaps=0, input_epoch=0, fs=48000,
                                        latest=None, latest_epoch=0,
                                        dsp=SimpleNamespace(hop=32768))
        window.audio_state = 'starting'
        window.audio_state = 'running'
        f = np.fft.rfftfreq(65536, 1/48000)
        scale = np.log2(np.maximum(f, 20)/20)
        coh = .62 + .34*np.sin(scale*25)
        traces = [Trace(f, 6*np.sin(scale+i*.06), 135*np.sin(scale*2+i*.03),
                        coh, np.full_like(f, -60), 48000, 0)
                  for i in range(8)]
        image = QtGui.QImage(window.size(), QtGui.QImage.Format.Format_RGB32)
        counts = {key: [] for key in ('redraw', 'set_curve_data_total', 'render_live_frame', 'paint')}
        set_curve = window.set_curve_data
        curve_ns = 0

        def timed_curve(*args, **kwargs):
            nonlocal curve_ns
            start = perf_counter_ns()
            set_curve(*args, **kwargs)
            curve_ns += perf_counter_ns() - start

        with patch.object(window, 'set_curve_data', side_effect=timed_curve):
            for i in range(repetitions+6):
                window.live = traces[i % len(traces)]
                curve_ns = 0
                start = perf_counter_ns()
                window.redraw(live_only=True)
                redraw_done = perf_counter_ns()
                window.render_live_frame()
                render_done = perf_counter_ns()
                window.render(image)
                paint_done = perf_counter_ns()
                if i >= 6:
                    for points, elapsed in zip(counts.values(), (
                            redraw_done-start, curve_ns, render_done-redraw_done, paint_done-render_done)):
                        points.append(elapsed/1e6)
        result = {key: {'p50_ms': float(np.median(points)), 'p95_ms': float(np.percentile(points, 95))}
                  for key, points in counts.items()}
        result['render_interval_ms'] = window.render_timer.interval()
        result['curve_points'] = {':'.join(key): len(curve.getOriginalDataset()[0])
                                  for key, curve in window.curves.items()
                                  if curve.getOriginalDataset()[0] is not None}
        return result
    finally:
        window.engine = None
        case.tearDown()
        case.doCleanups()


def peak_working_set():
    if sys.platform == 'win32':
        class Counters(ctypes.Structure):
            _fields_ = [('cb', ctypes.c_ulong), ('faults', ctypes.c_ulong)] + [
                (f'value_{i}', ctypes.c_size_t) for i in range(8)]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        ok = ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(kernel.GetCurrentProcess()), ctypes.byref(counters), counters.cb)
        if not ok:
            raise OSError('GetProcessMemoryInfo failed')
        return counters.value_0
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == 'darwin' else 1024)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--generator-display', action='store_true', help='Measure a finite live display with pink noise active')
    parser.add_argument('--check', action='store_true', help='Exit nonzero if a performance budget fails')
    args = parser.parse_args()
    if args.generator_display:
        report = json.dumps({str(bands): generator_display_benchmark(bands) for bands in (0, 12)}, indent=2)+'\n'
        if args.output:
            args.output.write_text(report, encoding='utf-8')
        print(report)
        return 0
    startup_peak = peak_working_set()
    callbacks = {f'{mode}_{frames}': callback_benchmark(48000, frames, 2400, mode == 'duplex')
                 for frames in (128, 1024) for mode in ('input', 'duplex')}
    dsp = {}
    for size in (8192, 32768, 65536):
        dsp[str(size)], trace = dsp_benchmark(48000, size, 160)
    display = display_benchmark(trace, 72)
    peak = peak_working_set()
    failures = [
        name for name, result in callbacks.items()
        if result['p99_ms'] >= result['budget_ms'] or result['queue_gaps']
    ]
    if any(item['p95_ms'] >= int(size) / (2 * 48000) * 250
           for size, item in dsp.items()):
        failures.append('dsp_hop_budget')
    if display['median_frame_throughput_fps'] < 30:
        failures.append('display_30_fps')
    if peak > 512 * 1024**2:
        failures.append('peak_working_set_512_mib')
    data = dict(environment=dict(python=platform.python_version(), platform=platform.platform(),
                                 libraries={p: version(p) for p in ('numpy','scipy','PySide6','pyqtgraph')}),
                workload=dict(fs=48000, saved_traces=4, display_fft=65536, smoothing_bands=12),
                callbacks=callbacks, dsp=dsp, display=display,
                startup_peak_bytes=startup_peak, peak_working_set_bytes=peak,
                failed_budgets=failures)
    report = json.dumps(data, indent=2) + '\n'
    if args.output:
        args.output.write_text(report, encoding='utf-8')
    print(report)
    return int(args.check and bool(failures))


if __name__ == '__main__':
    sys.exit(main())
