import sys, os, threading, queue, json, csv, time, logging, faulthandler
from collections import ChainMap
from contextlib import ExitStack
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from PySide6 import QtWidgets as Q, QtCore as C, QtGui as G
import pyqtgraph as pg
from smart_autophase.audio import AudioEngine, sd
from smart_autophase.core.dsp import propose_eq, eq_curve, align_pair, average_positions
from smart_autophase.core.calibration import load_microphone_calibration
from smart_autophase.core import storage
from smart_autophase.windows import drivers
from smart_autophase.advisor import ai
from smart_autophase.advisor import analysis as advisor
from smart_autophase.windows import device_detection
from smart_autophase.core.diagnostics import impulse_preview
from smart_autophase.core.display_processing import DisplayAverage, split_confidence, break_phase_wrap, RenderTransition, OctaveGrid, octave_smooth
from smart_autophase.core.spectrum_processing import spectrum_values, spectrum_history_row
from smart_autophase.ui.ui_theme import style_plot, STYLE as MODERN_STYLE
from smart_autophase.ui.language_ui import LanguageUI, message_text
from smart_autophase.ui.notifications import NotificationCenter, install_exception_hooks
from smart_autophase.core.errors import AppError
from smart_autophase.core.measurement_state import MeasurementState, Transport
from smart_autophase.core.measurement_quality import analysis_bins
from smart_autophase.core.validation import acquisition, analysis_range, trace_data
from smart_autophase.ui.cross_wizard import CrossWizard
from smart_autophase.support import render_support_report
from smart_autophase.version import RELEASE_PAGE, VERSION, safe_audio_requested

COLORS=['#f5c568','#65aaff','#c797fa','#ff8484','#72e1b9','#b6d86f']
LIVE_TRACE_COLOR = '#64e45e'
SHUTDOWN_ERROR_LIMIT = 3
LIVE_RENDER_INTERVAL_MS = 16
FREQUENCY_VIEW = (float(np.log10(20)), float(np.log10(20000)))
TF_PLOTS = ('phase', 'mag', 'coh')
PLOT_LEVEL_RANGES = {'phase': (-180, 180), 'mag': (-18, 18), 'coh': (0, 100), 'rta': (-120, 0)}
IMPULSE_VIEW = (-45, 45)


class FrequencyCurve(pg.PlotDataItem):
    """Clip ordered frequency data and keep gaps intact during rendering."""

    def __init__(self, *, pen, allow_reduction=True):
        self.regular_grid = False
        self.allow_reduction = allow_reduction
        super().__init__(pen=pen, connect='finite')
        self.setClipToView(True)
        self.setDownsampling(ds=1, auto=False, method='peak')

    def setData(self, *args, **kwargs):
        if len(args) == 2:
            x, y = args
            finite = bool(np.isfinite(y).all() and np.isfinite(x).all())
            kwargs.update(connect='all' if finite else 'finite',
                          skipFiniteCheck=finite,
                          autoDownsample=finite and self.regular_grid and self.allow_reduction)
        super().setData(*args, **kwargs)


def frequency_curve(plot, pen, kind):
    curve = FrequencyCurve(pen=pen, allow_reduction=kind != 'phase')
    plot.addItem(curve)
    return curve


class ZoomInViewBox(pg.ViewBox):
    """Bound the horizontal range and allow only cursor-centered zoom in."""

    def __init__(self, limits):
        super().__init__(enableMenu=False)
        self.setLimits(xMin=limits[0], xMax=limits[1])
        self.setXRange(*limits, padding=0)

    def wheelEvent(self, event, axis=None):
        if event.delta() > 0 and axis in (None, self.XAxis):
            super().wheelEvent(event, axis=self.XAxis)
        else:
            event.accept()

    def mouseDragEvent(self, event, axis=None):
        event.accept()


class Window(Q.QMainWindow):
    def __init__(self):
        super().__init__()
        self.transport=Transport(); self.dirty=False; self.health_active=set(); self.health_counts={}; self.health_last={}; self.current_notice=None
        self.notices=NotificationCenter(self)
        self.mic_calibration=None;self.last_source=None
        self.notices.posted.connect(self.show_notification,C.Qt.ConnectionType.QueuedConnection)
        self.setWindowTitle(f'Smart AutoPhase EQ | v{VERSION}')
        self.resize(1500,900); self.setMinimumSize(950,620)
        self.engine=None; self.live=None; self.traces=[]; self.filters=[]; self.preview=None; self.jobs=queue.Queue(); self.busy=False; self.updates=[]; self.last=None
        self.audio_state='idle'; self.restart_after=0.; self.audio_fault=False; self.asio_confirmed=False; self.last_cursor_at=0.; self.last_meter_at=0.; self.last_impulse_at=0.; self.last_health_log=0.
        self.shutdown_failures=0; self.shutdown_pending=None
        self._stop_job=None; self._close_after_stop=False
        self.last_audio_stop_reason=None; self.last_audio_counters={}
        root=Q.QWidget(); self.setCentralWidget(root)
        outer=Q.QVBoxLayout(root); outer.setContentsMargins(6,6,6,6); outer.setSpacing(4)
        bar=Q.QHBoxLayout(); bar.setSpacing(4); outer.addLayout(bar)
        menu=self.menuBar()
        file_menu=menu.addMenu('File'); file_menu.addAction('Open session',self.load); file_menu.addAction('Save session',self.save); file_menu.addAction('Export CSV',self.export); file_menu.addSeparator(); file_menu.addAction('Exit',self.close)
        config=menu.addMenu('Config'); config.addAction('Refresh devices',self.refresh); config.addAction('Driver Manager',self.driver_dialog)
        view=menu.addMenu('View'); view.addAction('Transfer Function',lambda:self.set_view('tf')); view.addAction('Spectrum',lambda:self.set_view('rta')); view.addAction('Spectrograph',self.open_spectrograph); view.addAction('All plots',lambda:self.set_view('all')); view.addAction('Reset zoom',self.reset_zoom); view.addAction('Timer',self.show_timer)
        help_menu=menu.addMenu('Help')
        help_menu.addAction('Export support report…',self.export_support_report)
        help_menu.addAction('Open release page…',self.open_release_page)
        brand=self.heading('SMART AUTOPHASE EQ'); bar.addWidget(brand); bar.addSpacing(10)
        self.views=Q.QButtonGroup(self); self.view_buttons={}
        for mode,label in [('tf','Transfer Function'),('rta','Spectrum'),('all','All plots')]:
            b=self.button(bar,label,lambda checked=False,m=mode:self.set_view(m))
            b.setObjectName('toolbarTab'); b.setCheckable(True); self.views.addButton(b); self.view_buttons[mode]=b
        self.cross_wizard=None
        self.button(bar,'Auto Cross',self.open_auto_cross)
        bar.addStretch()
        if safe_audio_requested():
            self.safe_audio_label=Q.QLabel('Safe Audio')
            self.safe_audio_label.setToolTip('ASIO is disabled in this session.')
            bar.addWidget(self.safe_audio_label)
        self.language_button=Q.QPushButton('VI / EN'); bar.addWidget(self.language_button)
        # Transport controls live in the right control strip.

        split=Q.QSplitter(C.Qt.Orientation.Horizontal); split.setChildrenCollapsible(False); outer.addWidget(split,1)
        left=Q.QFrame(); left.setObjectName('panel'); left.setMinimumWidth(145)
        l=Q.QVBoxLayout(left); l.setContentsMargins(6,6,6,6); l.setSpacing(4)
        l.addWidget(self.heading('TRANSFER FUNCTION'))
        session_header=Q.QHBoxLayout(); l.addLayout(session_header); session_header.addWidget(Q.QLabel('Session Data'),1)
        self.button(session_header,'⋯',self.trace_menu).setToolTip('Trace visibility and selection')
        self.list=Q.QListWidget(); self.list.setDragEnabled(True); self.list.setDragDropMode(Q.QAbstractItemView.DragDropMode.DragOnly); self.list.setDefaultDropAction(C.Qt.DropAction.CopyAction); self.list.setTextElideMode(C.Qt.TextElideMode.ElideRight); self.list.setHorizontalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.list.setSelectionMode(Q.QAbstractItemView.SelectionMode.ExtendedSelection); self.list.itemChanged.connect(self.redraw); l.addWidget(self.list,1)
        self.list.setContextMenuPolicy(C.Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.trace_context_menu)
        hint=Q.QLabel('Check: show trace / Ctrl: multi-select'); hint.setWordWrap(True); hint.setObjectName('muted'); self.list.setToolTip(hint.text()); hint.hide()
        self.role=Q.QComboBox(); self.role.addItems(advisor.ROLES); l.addWidget(self.role)
        self.button(l,'Set role on selected',self.assign_role)
        self.capture_btn=self.button(l,'Capture',self.capture); self.capture_btn.setObjectName('accent')
        b=Q.QHBoxLayout(); l.addLayout(b); self.button(b,'Rename',self.rename); self.button(b,'Delete',self.delete)
        self.button(l, 'Change color…', lambda: self.choose_trace_color())
        l.addWidget(self.heading('SESSION'))
        b=Q.QHBoxLayout(); l.addLayout(b); self.button(b,'Open',self.load); self.button(b,'Save',self.save)
        self.button(l,'Export CSV',self.export); split.addWidget(left)

        center=Q.QWidget(); center.setMinimumWidth(380)
        p=Q.QVBoxLayout(center); p.setContentsMargins(0,0,0,0); p.setSpacing(3)
        acquisition = Q.QHBoxLayout()
        p.addLayout(acquisition)
        acquisition.addWidget(Q.QLabel('Sample rate (Hz)'))
        self.fs = Q.QComboBox()
        self.fs.addItems(['44100', '48000', '88200', '96000'])
        self.fs.setCurrentText('48000')
        self.fs.setToolTip('Stop measurement before changing sample rate')
        acquisition.addWidget(self.fs)
        acquisition.addWidget(Q.QLabel('FFT size'))
        self.n = Q.QComboBox()
        self.n.addItems(['32768','65536','16384','8192','4096','131072'])
        acquisition.addWidget(self.n)
        acquisition.addWidget(Q.QLabel('Min. coherence'))
        self.plot_coherence = Q.QSpinBox()
        self.plot_coherence.setRange(0, 100)
        self.plot_coherence.setSuffix(' %')
        self.plot_coherence.setToolTip('At 0%, show available bins with positive coherence. The plot uses raw coherence where available. EQ and Capture use measurement quality checks.')
        acquisition.addWidget(self.plot_coherence)
        acquisition.addWidget(Q.QLabel('Clarity'))
        self.clarity=Q.QSlider(C.Qt.Orientation.Horizontal); self.clarity.setRange(0,100); self.clarity.setMinimumWidth(85); self.clarity.setMaximumWidth(140)
        self.clarity.setToolTip('Min. coherence sets the bright trace. Clarity reveals finite bins below it as a dim trace. At 100%, all bins with positive coherence can be shown. Display only.')
        acquisition.addWidget(self.clarity)
        self.clarity_label=Q.QLabel('0%'); self.clarity_label.setMinimumWidth(32); acquisition.addWidget(self.clarity_label)
        self.clarity.valueChanged.connect(lambda v:self.clarity_label.setText(f'{v}%'))
        self.stable_display=Q.QCheckBox('Stable display'); self.stable_display.setChecked(True); self.stable_display.setToolTip('Smooth motion between live FFT updates. Captures and export use measurement data.'); acquisition.addWidget(self.stable_display)
        acquisition.addStretch()
        self.cursor=Q.QLabel('CURSOR     — Hz      — dB      — °'); self.cursor.setObjectName('cursor'); p.addWidget(self.cursor)
        self.graph_split=Q.QSplitter(C.Qt.Orientation.Vertical); self.graph_split.setChildrenCollapsible(False); p.addWidget(self.graph_split,1)
        self.plots={}; self.curves={}; self.panes={}; self.analysis_regions=[]; self.phase_reference=None; self.focus_names=None
        self.cursor_guides = {}
        self.plot_viewports = {}
        self.hovered_plot = None
        self.cursor_log_frequency = None
        self.smoothing = {}; self.octave_grids = {}; self.display_average=DisplayAverage(); self.render_transition=RenderTransition(); self.display_context=None
        frequencies=[31.5,63,125,250,500,1000,2000,4000,8000,16000]
        ticks=[(float(np.log10(f)),f'{f/1000:g}k' if f>=1000 else f'{f:g}') for f in frequencies]
        minor=[(float(np.log10(f*2**(j/3))),'') for f in [15.75]+frequencies for j in (1,2) if 20<=f*2**(j/3)<=20000]
        for k,title,unit in [('phase','PHASE','Phase (deg)'),('mag','MAGNITUDE','Level (dB)'),('coh','COHERENCE','%'),('rta','SPECTRUM / RTA','dBFS RMS')]:
            pane=Q.QFrame(); pane.setObjectName('plotPanel')
            v=Q.QVBoxLayout(pane); v.setContentsMargins(1,1,1,1); v.setSpacing(0)
            header = Q.QHBoxLayout()
            v.addLayout(header)
            label=Q.QLabel(title.title()); label.setObjectName('plotTitle'); header.addWidget(label,1)
            if k in ('phase', 'mag', 'coh'):
                smoothing = Q.QComboBox()
                smoothing.setAccessibleName(f'{title} smoothing')
                for label, bands in [('Off', 0), ('1/24 octave', 24), ('1/12 octave', 12),
                                     ('1/6 octave', 6), ('1/3 octave', 3), ('1/2 octave', 2)]:
                    smoothing.addItem(label, bands)
                smoothing.setCurrentIndex({'phase': 3, 'mag': 3, 'coh': 2}[k])
                smoothing.setObjectName('plotSmoothing')
                smoothing.setToolTip('Fractional octave display smoothing; does not change captured data')
                header.addWidget(smoothing)
                self.smoothing[k] = smoothing
            if k=='rta':
                self.rta_bands=Q.QComboBox(); self.rta_bands.addItem('Narrowband RMS',0)
                for band in (1,3,6,12,24): self.rta_bands.addItem(f'1/{band} octave RMS' if band>1 else '1 octave RMS',band)
                self.rta_bands.setCurrentIndex(2); header.addWidget(self.rta_bands)
                self.button(header,'Spectrograph',self.open_spectrograph)
            g=pg.PlotWidget(viewBox=ZoomInViewBox(FREQUENCY_VIEW),enableMenu=False); g.setBackground('#000000'); g.setLogMode(x=True,y=False)
            g.setLabel('left',unit); g.showGrid(x=True,y=True,alpha=.16)
            g.setYRange(*PLOT_LEVEL_RANGES[k],padding=0)
            axis=g.getAxis('bottom'); axis.enableAutoSIPrefix(False); axis.setTicks([ticks,minor])
            if k=='phase': g.getAxis('left').setTicks([[(v,str(v)) for v in range(-180,181,30)]])
            elif k=='mag': g.getAxis('left').setTicks([[(v,str(v)) for v in range(-60,61,3)]])
            g.getViewBox().disableAutoRange()
            if k=='mag':
                zero=pg.InfiniteLine(pos=0,angle=0,movable=False,pen=pg.mkPen('#94999c',width=1)); g.addItem(zero,ignoreBounds=True)
            for axis_name in ('left','bottom'):
                ax=g.getAxis(axis_name); ax.setPen(pg.mkPen('#666666')); ax.setTextPen(pg.mkPen('#c7c7c7'))
            g.getAxis('left').setWidth(54); g.getPlotItem().hideButtons()
            style_plot(g, k)
            g.setLabel('bottom','Frequency (Hz)'); g.getAxis('bottom').enableAutoSIPrefix(False)
            self.register_plot_cursor(g, k)
            v.addWidget(g,1); self.graph_split.addWidget(pane); self.plots[k]=g; self.panes[k]=pane
        impulse_pane=Q.QFrame(); impulse_pane.setObjectName('plotPanel')
        il=Q.QVBoxLayout(impulse_pane); il.setContentsMargins(1,1,1,1); il.setSpacing(0); il.addWidget(self.heading('IMPULSE / BAND-LIMITED TF'))
        self.impulse=pg.PlotWidget(viewBox=ZoomInViewBox(IMPULSE_VIEW),enableMenu=False); self.impulse.setBackground('#121212'); self.impulse.setLabel('bottom','Time (ms)'); self.impulse.setLabel('left','Relative (%)'); self.impulse.getAxis('left').setWidth(54); self.impulse.showGrid(x=True,y=True,alpha=.16); self.impulse.getViewBox().disableAutoRange(); self.impulse.setYRange(-100,100,padding=0); self.impulse.getPlotItem().hideButtons(); il.addWidget(self.impulse,1)
        style_plot(self.impulse, 'impulse')
        self.register_plot_cursor(self.impulse, 'impulse')
        self.impulse_curve=self.impulse.plot(pen=pg.mkPen('#77cb6b',width=1),connect='finite'); self.impulse_note=Q.QLabel('No valid transfer function'); il.addWidget(self.impulse_note)
        self.graph_split.insertWidget(0,impulse_pane); self.impulse_pane=impulse_pane
        mag = self.plots['mag'].getPlotItem()
        mag.showAxis('right')
        coherence_axis = mag.getAxis('right')
        coherence_axis.setLabel('Coherence (%)')
        coherence_axis.setWidth(54)
        coherence_axis.setTicks([[(value, str(value)) for value in range(0, 101, 20)]])
        self.coh_view = pg.ViewBox(enableMenu=False, enableMouse=False)
        mag.scene().addItem(self.coh_view)
        coherence_axis.linkToView(self.coh_view)
        self.coh_view.setXRange(*FREQUENCY_VIEW,padding=0)
        # Reserve the upper half for 0–100% independently of the dB zoom.
        self.coh_view.setYRange(-100, 100, padding=0)
        self.coh_view.disableAutoRange()
        self.coh_overlay = FrequencyCurve(pen=pg.mkPen('#f04444', width=2))
        self.coh_overlay.regular_grid = True
        self.coh_view.addItem(self.coh_overlay)
        self.render_curves = ChainMap(self.curves, {'coherence-overlay': self.coh_overlay,
                                                   'impulse-preview': self.impulse_curve})
        def sync_overlay_geometry():
            self.coh_view.setGeometry(mag.vb.sceneBoundingRect())
        mag.vb.sigResized.connect(sync_overlay_geometry); sync_overlay_geometry()
        for k in TF_PLOTS:
            self.plots[k].getViewBox().sigXRangeChanged.connect(self.sync_tf_frequency_range)
        for k in ('phase','coh','rta'):
            self.plots[k].showAxis('right'); self.plots[k].getAxis('right').setWidth(54); self.plots[k].getAxis('right').setStyle(showValues=False)
        split.addWidget(center)

        right=Q.QFrame(); right.setObjectName('controlStrip'); right.setMinimumWidth(265); right.setMaximumWidth(330)
        s=Q.QVBoxLayout(right); s.setContentsMargins(4,4,4,4); s.setSpacing(4)
        self.held=False; self.rms_max=None; self.track_at=0.; self.started_at=None; self.elapsed=0.
        self.modes=Q.QButtonGroup(self)
        mode=Q.QHBoxLayout(); mode.setSpacing(3); s.addLayout(mode)
        self.real_mode=self.button(mode,'Real Time',lambda:self.set_view('tf'))
        self.impulse_mode=self.button(mode,'Impulse',lambda:self.set_view('impulse'))
        for w in (self.real_mode,self.impulse_mode):
            w.setCheckable(True); w.setObjectName('modeButton'); self.modes.addButton(w)
        spl=self.button(mode,'SPL',lambda:None); spl.setEnabled(False); spl.setToolTip('Calibrated SPL is not available in this version')

        level_box=Q.QFrame(); level_box.setObjectName('stripMeter'); s.addWidget(level_box)
        lv=Q.QVBoxLayout(level_box); lv.setContentsMargins(6,3,6,4); lv.setSpacing(2)
        src=Q.QHBoxLayout(); src.addStretch(); self.meter_source=Q.QComboBox(); self.meter_source.addItems(['MIC','REF']); self.meter_source.setToolTip('Smoothed input RMS (400 ms time constant), not acoustic SPL'); src.addWidget(self.meter_source); lv.addLayout(src)
        meter_row=Q.QHBoxLayout(); lv.addLayout(meter_row)
        self.rms_value=Q.QLabel('—'); self.rms_value.setObjectName('rmsValue'); self.rms_value.setAlignment(C.Qt.AlignmentFlag.AlignCenter); meter_row.addWidget(self.rms_value,1)
        unit=Q.QLabel('dBFS RMS'); meter_row.addWidget(unit)
        mx=Q.QHBoxLayout(); mx.addStretch(); self.rms_label=Q.QLabel('Max RMS —'); mx.addWidget(self.rms_label)
        self.reset_rms=self.button(mx,'●',self.clear_rms); self.reset_rms.setObjectName('tinyButton'); self.reset_rms.setFixedWidth(19); self.reset_rms.setToolTip('Reset maximum RMS'); lv.addLayout(mx)
        self.meter_source.currentIndexChanged.connect(self.clear_rms)

        tf=Q.QFrame(); tf.setObjectName('stripGroup'); s.addWidget(tf,1)
        t=Q.QVBoxLayout(tf); t.setContentsMargins(6,5,6,6); t.setSpacing(4)
        t.addWidget(self.strip_title('Transfer Function'))
        avg=Q.QHBoxLayout(); avg.addWidget(Q.QLabel('Averaging Depth:'),1)
        self.average=Q.QComboBox(); self.average.addItems(['4','5','6','8','12','16','32']); self.average.setCurrentText('6'); avg.addWidget(self.average); t.addLayout(avg)
        self.average.setToolTip('Higher depth steadies the measurement and slows live motion. Changes reset averaging.')
        self.average.currentTextChanged.connect(self.set_average_depth)
        transport=Q.QHBoxLayout(); transport.setSpacing(2); t.addLayout(transport)
        self.run_btn=self.button(transport,'Start',lambda:self.start(False)); self.run_btn.setToolTip('Run hardware measurement'); self.run_btn.setIcon(self.style().standardIcon(Q.QStyle.StandardPixmap.SP_MediaPlay)); self.run_btn.setObjectName('transport')
        self.stop_btn=self.button(transport,'Stop',self.stop); self.stop_btn.setToolTip('Stop measurement'); self.stop_btn.setIcon(self.style().standardIcon(Q.QStyle.StandardPixmap.SP_MediaStop)); self.stop_btn.setObjectName('transport'); self.stop_btn.setEnabled(False)
        self.hold_btn=self.button(transport,'Ⅱ',lambda:None); self.hold_btn.setCheckable(True); self.hold_btn.toggled.connect(self.set_hold); self.hold_btn.setToolTip('Hold display and mute internal generator; audio stream remains open'); self.hold_btn.setObjectName('transport'); self.hold_btn.setEnabled(False)
        tools=Q.QHBoxLayout(); tools.setSpacing(2); t.addLayout(tools)
        self.track_btn=self.button(tools,'Track',lambda:None); self.track_btn.setCheckable(True); self.track_btn.toggled.connect(self.set_track); self.track_btn.setEnabled(False); self.track_btn.setToolTip('Automatically track small, stable, high-correlation delay changes')
        self.button(tools,'⚙',lambda:self.open_settings(0)).setToolTip('Audio configuration')

        self.engine_card=Q.QFrame(); self.engine_card.setObjectName('engineCard'); t.addWidget(self.engine_card)
        ec=Q.QVBoxLayout(self.engine_card); ec.setContentsMargins(5,4,5,4); ec.setSpacing(3)
        er=Q.QHBoxLayout(); ec.addLayout(er); self.engine_led=Q.QLabel('●'); self.engine_led.setObjectName('engineLed'); er.addWidget(self.engine_led)
        self.engine_name=Q.QLabel('TF 1'); er.addWidget(self.engine_name,1)
        self.engine_play=self.button(er,'▶',lambda:self.start(False)); self.engine_play.setFixedWidth(28); self.engine_play.setToolTip('Start the configured TF engine')
        self.meters=[]; self.levels=[]
        for name in ('R','M'):
            r=Q.QHBoxLayout(); r.setSpacing(3); r.addWidget(Q.QLabel(name))
            meter=Q.QProgressBar(); meter.setRange(0,600); meter.setTextVisible(False); meter.setFixedHeight(7); r.addWidget(meter,1); self.meters.append(meter)
            label=Q.QLabel('—'); label.setObjectName('miniLevel'); label.setMinimumWidth(34); r.addWidget(label); self.levels.append(label); ec.addLayout(r)
        drow=Q.QHBoxLayout(); drow.addWidget(Q.QLabel('Delay'),1)
        self.delay=Q.QDoubleSpinBox(); self.delay.setRange(-500,500); self.delay.setDecimals(6); self.delay.setSuffix(' ms'); self.delay.setSingleStep(.1); self.delay.setMaximumWidth(105); drow.addWidget(self.delay); ec.addLayout(drow)
        self.delay.editingFinished.connect(self.apply_delay_if_running)
        dr=Q.QHBoxLayout(); dr.setSpacing(2); ec.addLayout(dr)
        self.find_btn=self.button(dr,'Find',self.find); self.find_btn.setToolTip('Find measurement delay')
        self.apply_btn=self.button(dr,'Set',self.set_delay); self.apply_btn.setToolTip('Apply measurement compensation')
        self.minus_btn=self.button(dr,'−',lambda:self.adjust_delay(-.1)); self.plus_btn=self.button(dr,'+',lambda:self.adjust_delay(.1))
        for w in (self.find_btn,self.apply_btn,self.minus_btn,self.plus_btn): w.setEnabled(False)
        self.button(t,'Audio settings',lambda:self.open_settings(0)).setToolTip('Configure the single supported TF engine; simultaneous engines are not yet supported')
        self.demo_btn=self.button(t,'Demo',lambda:self.start(True)); self.demo_btn.setToolTip('Synthetic signal; does not open hardware')
        t.addStretch()
        self.timer_label=Q.QLabel('00:00'); self.timer_label.setObjectName('muted'); self.timer_label.setAlignment(C.Qt.AlignmentFlag.AlignCenter); self.timer_label.hide(); t.addWidget(self.timer_label)

        gen=Q.QFrame(); gen.setObjectName('stripGroup'); s.addWidget(gen)
        gn=Q.QVBoxLayout(gen); gn.setContentsMargins(5,4,5,5); gn.setSpacing(3); gn.addWidget(self.strip_title('Signal Generator'))
        gline=Q.QHBoxLayout(); gline.setSpacing(3); gn.addLayout(gline)
        self.noise_type=Q.QComboBox(); self.noise_type.addItem('Pink Noise'); self.noise_type.setToolTip('Band-limited pink noise'); gline.addWidget(self.noise_type,1)
        self.noise_level=Q.QSpinBox(); self.noise_level.setRange(-65,-10); self.noise_level.setValue(-10); self.noise_level.setSuffix(' dB'); self.noise_level.setToolTip('Digital peak level (dBFS); limited to -10 dBFS. Lower amplifier gain before enabling.'); self.noise_level.setMaximumWidth(76); gline.addWidget(self.noise_level)
        self.noise_play=self.button(gline,'Off',lambda:None); self.noise_play.setObjectName('noiseToggle'); self.noise_play.setCheckable(True); self.noise_play.toggled.connect(self.set_noise); self.noise_play.setEnabled(False); self.noise_play.setMinimumWidth(44)
        self.noise_level.valueChanged.connect(lambda _:self.set_noise(self.noise_play.isChecked()))
        gout=Q.QHBoxLayout(); gout.setSpacing(3); gn.addLayout(gout); gout.addWidget(Q.QLabel('Output'))
        self.noise_output=Q.QSpinBox(); self.noise_output.setRange(1,2); self.noise_output.setValue(2); gout.addWidget(self.noise_output,1)
        self.button(gout,'−',lambda:self.noise_level.stepDown()).setToolTip('Reduce generator level by 1 dB')
        self.button(gout,'+',lambda:self.noise_level.stepUp()).setToolTip('Increase generator level by 1 dB')
        self.output_device=Q.QComboBox(); self.output_device.setPlaceholderText('Select matching output'); self.output_device.setSizeAdjustPolicy(Q.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon); self.output_device.setMinimumContentsLength(10); self.output_device.setToolTip('Choose playback endpoint before Run'); gn.addWidget(self.output_device)
        self.generator_note=Q.QLabel('Choose output before Run'); self.generator_note.setObjectName('muted'); self.generator_note.setWordWrap(True); gn.addWidget(self.generator_note)
        self.output_rows=[]; self.input_rows=[]; self.device_signature=None; self.manual_input=False; self.manual_output=False; self.last_device_scan=0.; self.device_change_pending=False

        self.spectro=None; self.spectro_last_slot=None; self.spectro_last_trace=None; self.spectro_epoch=None
        self.settings=Q.QDialog(self); self.settings.setWindowTitle('Smart AutoPhase EQ — Configuration / Analysis'); self.settings.resize(620,480)
        dl=Q.QVBoxLayout(self.settings); tabs=Q.QTabWidget(); self.settings_tabs=tabs; tabs.tabBar().hide(); dl.addWidget(tabs)
        measure=Q.QWidget(); tabs.addTab(measure,'Measure')
        m=Q.QVBoxLayout(measure); m.setContentsMargins(12,12,12,12); m.setSpacing(9)
        def group(title):
            frame=Q.QFrame(); frame.setObjectName('settingsGroup'); m.addWidget(frame)
            layout=Q.QVBoxLayout(frame); layout.setContentsMargins(12,10,12,10); layout.setSpacing(7)
            layout.addWidget(self.heading(title)); return layout
        def field(row,label,widget):
            col=Q.QVBoxLayout(); col.setSpacing(4); col.addWidget(Q.QLabel(label)); col.addWidget(widget); row.addLayout(col,1)
        devices=group('INPUT DEVICE')
        self.device=Q.QComboBox(); self.device.setPlaceholderText('Connect or select audio interface'); self.device.setMinimumContentsLength(12); self.device.setSizeAdjustPolicy(Q.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        row=Q.QHBoxLayout(); devices.addLayout(row); field(row,'Sound card',self.device)
        self.refresh_btn=self.button(row,'↻',lambda:self.refresh(force=True)); self.refresh_btn.setToolTip('Refresh devices')
        self.auto_device=Q.QCheckBox('Automatically select sound card'); self.auto_device.setChecked(True); devices.addWidget(self.auto_device)
        self.detect_note=Q.QLabel('Detecting installed audio endpoints…'); self.detect_note.setObjectName('muted'); self.detect_note.setWordWrap(True); devices.addWidget(self.detect_note)
        self.device.activated.connect(self.input_selected); self.output_device.activated.connect(self.output_selected)
        self.auto_device.toggled.connect(self.auto_device_changed)
        routing=group('INPUT / OUTPUT')
        self.ref=Q.QSpinBox(); self.mic=Q.QSpinBox(); self.ref.setRange(1,2); self.mic.setRange(1,2); self.ref.setValue(2); self.mic.setValue(1)
        row=Q.QHBoxLayout(); routing.addLayout(row); field(row,'MIC — Measurement',self.mic); field(row,'REF — Reference',self.ref)
        self.ref.setToolTip('Reference (electrical loopback)'); self.mic.setToolTip('Measurement (microphone)')
        self.output_route=Q.QComboBox(); self.output_route.addItem('Speaker + REF loopback',True); self.output_route.addItem('Speaker only',False)
        self.output_route.setToolTip('Paired output also carries pink noise. Connect the paired output to a line input with phantom power off; lower loudspeaker gain before enabling.')
        # Reparent the actual controls instead of maintaining a second set.
        gn.removeWidget(self.output_device); gout.removeWidget(self.noise_output)
        row=Q.QHBoxLayout(); routing.addLayout(row); field(row,'Output device',self.output_device); field(row,'Speaker output',self.noise_output)
        row=Q.QHBoxLayout(); routing.addLayout(row); field(row,'Output routing',self.output_route)
        self.swap_btn=Q.QPushButton(self.settings); self.swap_btn.hide()
        self.wiring_preset=Q.QPushButton(self.settings); self.wiring_preset.hide()
        self.route_btn=self.button(tools,'Check',self.check_routing); self.route_btn.setToolTip('Check routing / delay (no change)'); self.route_btn.setEnabled(False)
        self.route_note=Q.QLabel(); self.route_note.hide()
        config.addAction('Focusrite routing preset',self.apply_wiring_preset)
        config.addAction('Electrical loopback check',self.check_loopback)
        measurement=group('MEASUREMENT SETTINGS')
        acquisition.removeWidget(self.fs); acquisition.removeWidget(self.n)
        for index in range(acquisition.count()-1,-1,-1):
            widget=acquisition.itemAt(index).widget()
            if isinstance(widget,Q.QLabel) and widget.text() in ('Sample rate (Hz)','FFT size'):
                acquisition.removeWidget(widget); widget.deleteLater()
        row=Q.QHBoxLayout(); measurement.addLayout(row); field(row,'Sample rate (Hz)',self.fs); field(row,'FFT size',self.n)
        row=Q.QHBoxLayout();measurement.addLayout(row)
        self.calibration_btn=self.button(row,'Load mic calibration…',self.load_mic_calibration)
        self.clear_calibration_btn=self.button(row,'Clear mic calibration',self.clear_mic_calibration)
        self.calibration_label=Q.QLabel('No mic calibration');self.calibration_label.setWordWrap(True)
        self.calibration_label.setTextFormat(C.Qt.TextFormat.PlainText);measurement.addWidget(self.calibration_label)
        m.addStretch()
        self.controls=[self.device,self.ref,self.mic,self.fs,self.n,self.noise_output,self.output_route,self.output_device,self.swap_btn,self.wiring_preset,self.calibration_btn,self.clear_calibration_btn]
        self.output_device.currentIndexChanged.connect(self.output_channels)
        self.output_route.currentIndexChanged.connect(self.output_channels)
        self.noise_output.valueChanged.connect(self.output_channels)
        self.ref.valueChanged.connect(lambda _:self.ensure_distinct_channels(self.ref,self.mic))
        self.mic.valueChanged.connect(lambda _:self.ensure_distinct_channels(self.mic,self.ref))
        eq=Q.QWidget(); tabs.addTab(eq,'EQ / Phase')
        e=Q.QVBoxLayout(eq); e.setContentsMargins(6,6,6,6); e.setSpacing(5); e.addWidget(self.heading('TARGET / CROSSOVER'))
        form=Q.QFormLayout(); e.addLayout(form)
        self.lo=Q.QDoubleSpinBox(); self.lo.setRange(20,20000); self.lo.setValue(20); self.lo.setSuffix(' Hz')
        self.hi=Q.QDoubleSpinBox(); self.hi.setRange(20,20000); self.hi.setValue(20000); self.hi.setSuffix(' Hz')
        self.target=Q.QDoubleSpinBox(); self.target.setRange(-40,40); self.target.setValue(0); self.target.setSuffix(' dB')
        for label,w in [('Low',self.lo),('High',self.hi),('Target',self.target)]: form.addRow(label,w)
        self.target_line = pg.InfiniteLine(angle=0, pos=self.target.value(),
                                          pen=pg.mkPen('#679eb5', style=C.Qt.PenStyle.DotLine))
        self.plots['mag'].addItem(self.target_line, ignoreBounds=True)
        self.target.valueChanged.connect(self.target_line.setValue)
        self.multi_position_eq=Q.QCheckBox('Average selected positions for EQ');e.addWidget(self.multi_position_eq)
        self.eq_btn=self.button(e,'Auto EQ / Preview',self.auto_eq); self.eq_btn.setObjectName('accent'); self.align_btn=self.button(e,'Align 2 traces',self.align); self.button(e,'Clear EQ',self.clear_eq); e.addStretch()
        system=Q.QWidget(); tabs.addTab(system,'System')
        sy=Q.QVBoxLayout(system); sy.setContentsMargins(6,6,6,6); sy.setSpacing(4)
        sy.addWidget(self.heading('SYSTEM ANALYSIS'))
        self.environment=Q.QComboBox(); self.environment.addItems(list(advisor.PROFILES)); sy.addWidget(self.environment)
        self.confirm_pair=Q.QCheckBox('Same mic / reference / gain / clock'); sy.addWidget(self.confirm_pair)
        self.auto_review=Q.QCheckBox('Analyze after capture / stop'); self.auto_review.setChecked(False); sy.addWidget(self.auto_review)
        self.button(sy,'Analyze selected (1–8)',self.system_analysis).setObjectName('accent')
        self.button(sy,'Clear highlights',self.clear_analysis)
        legend=Q.QLabel('Phase: green aligned, amber attention, red cancellation risk. Mag: amber peak, purple dip, gray low coherence.'); legend.setWordWrap(True); sy.addWidget(legend)
        sy.addWidget(self.heading('SYNTHETIC TEST DATA'))
        self.scenario=Q.QComboBox(); self.scenario.addItems(list(advisor.SCENARIOS)); sy.addWidget(self.scenario)
        self.button(sy,'Load synthetic case',self.load_case); sy.addStretch()
        ai_tab=Q.QWidget(); tabs.addTab(ai_tab,'AI')
        a=Q.QVBoxLayout(ai_tab); a.setContentsMargins(6,6,6,6); a.addWidget(self.heading('AI ANALYSIS'))
        self.key=Q.QLineEdit(); self.key.setEchoMode(Q.QLineEdit.EchoMode.Password); self.key.setPlaceholderText('OpenAI API key (session only)'); a.addWidget(self.key)
        self.key.textChanged.connect(lambda key:self.notices.redactor.register(key) if len(key)>=8 else None)
        self.model=Q.QLineEdit('gpt-4.1-mini'); a.addWidget(Q.QLabel('Model')); a.addWidget(self.model); self.button(a,'Analyze selected system',self.ai_analysis); a.addStretch()
        log=Q.QWidget(); tabs.addTab(log,'Report'); ll=Q.QVBoxLayout(log)
        self.report=Q.QPlainTextEdit(); self.report.setReadOnly(True); self.report.setMinimumHeight(150); ll.addWidget(self.report)
        self.button(dl,'Close',self.settings.hide)
        config.addSeparator(); config.addAction('Audio settings',lambda:self.open_settings(0)); config.addAction('EQ / Phase',lambda:self.open_settings(1)); config.addAction('System analysis',lambda:self.open_settings(2)); config.addAction('AI',lambda:self.open_settings(3)); config.addAction('Report',lambda:self.open_settings(4))
        split.addWidget(right); split.setStretchFactor(0,0); split.setStretchFactor(1,1); split.setStretchFactor(2,0); split.setSizes([180,1080,280])
        for splitter in (split, self.graph_split):
            for index in range(1, splitter.count()):
                splitter.handle(index).setEnabled(False)

        footer=Q.QHBoxLayout(); outer.addLayout(footer)
        self.status=Q.QLabel('Stopped'); self.status.setObjectName('muted'); outer.addWidget(self.status)
        self.notification_label=Q.QLabel(); self.notification_label.setWordWrap(True); outer.addWidget(self.notification_label)
        self.button(footer,'Reset Avg',self.reset_average); self.button(footer,'Reset zoom',self.reset_zoom)
        self.button(footer,'dB +',lambda:self.zoom_db(.8))
        for label,panel in [('Data bar',left),('Control bar',right)]:
            b=self.button(footer,label,lambda checked,w=panel:w.setVisible(checked)); b.setCheckable(True); b.setChecked(True)
        self.list.itemSelectionChanged.connect(self.clear_analysis)
        self.list.currentItemChanged.connect(self.redraw)
        self.environment.currentIndexChanged.connect(self.clear_analysis)
        self.confirm_pair.toggled.connect(self.clear_analysis)
        for control in (self.lo,self.hi,self.target): control.valueChanged.connect(self.clear_analysis)
        self.set_view('tf')
        for smoothing in self.smoothing.values():
            smoothing.currentIndexChanged.connect(self.redraw)
        self.plot_coherence.valueChanged.connect(self.redraw)
        self.clarity.valueChanged.connect(self.redraw)
        self.stable_display.toggled.connect(self.redraw)
        self.rta_bands.currentIndexChanged.connect(self.redraw)
        self.timer = C.QTimer(self)
        self.timer.setTimerType(C.Qt.TimerType.CoarseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(25)
        self.render_timer=C.QTimer(self); self.render_timer.setTimerType(C.Qt.TimerType.PreciseTimer)
        self.render_timer.timeout.connect(self.render_live_frame); self.render_timer.start(LIVE_RENDER_INTERVAL_MS)
        self.language_ui=LanguageUI(self,self.language_button)
        self.refresh(force=True)
        self.redraw()
        self.sync_audio_buttons()

    @property
    def audio_state(self):
        state=self.transport.state
        if state==MeasurementState.FAULT: return 'idle'  # Compatibility; audio_fault still blocks every start.
        if state==MeasurementState.HOLD: return 'running'
        if state==MeasurementState.CAPTURING: return 'running' if self.engine else 'idle'
        return state.value

    @audio_state.setter
    def audio_state(self,value):
        self.transport.enter(MeasurementState.FAULT if value=='idle' and getattr(self,'audio_fault',False) else value)

    @property
    def held(self):
        return self.transport.state==MeasurementState.HOLD

    @held.setter
    def held(self,value):
        if value and self.transport.state==MeasurementState.RUNNING: self.transport.enter(MeasurementState.HOLD)
        elif not value and self.transport.state==MeasurementState.HOLD: self.transport.enter(MeasurementState.RUNNING)

    def ui_language(self):
        return 'vi' if getattr(getattr(self,'language_ui',None),'vi',True) else 'en'

    def calibrated(self,trace):
        return self.mic_calibration.apply(trace) if trace is not None and self.mic_calibration is not None and not trace.calibration else trace

    def load_mic_calibration(self):
        if self.transport.state!=MeasurementState.IDLE:return self.notify('WRONG_STATE',modal=True)
        tr=self.language_ui.tr_text
        path,_=Q.QFileDialog.getOpenFileName(self,tr('Load mic calibration…'),'','CSV / TXT / CAL (*.csv *.txt *.cal)')
        if not path:return
        choices=[tr('Measured microphone response (subtract)'),tr('Correction gains (add)')]
        choice,ok=Q.QInputDialog.getItem(self,tr('Mic calibration value meaning'),tr('Select the meaning of the file values'),choices,0,False)
        if not ok:return
        try:
            calibration=load_microphone_calibration(path,values_are_correction=choice==choices[1])
            self.mic_calibration=calibration
            self.calibration_label.setText(tr('Mic TF calibration')+': '+calibration.identifier)
            self.live=None;self.last=None;self.last_source=None;self.clear_eq()
            self.notify('CALIBRATION_LOADED')
        except Exception as error:self.err(error,'CALIBRATION_INVALID')

    def clear_mic_calibration(self):
        if self.transport.state!=MeasurementState.IDLE:return self.notify('WRONG_STATE',modal=True)
        self.mic_calibration=None;self.calibration_label.setText(self.language_ui.tr_text('No mic calibration'))
        self.live=None;self.last=None;self.last_source=None;self.clear_eq()
        self.notify('CALIBRATION_CLEARED')

    def notify(self,code,detail='',modal=False):
        return self.notices.publish(code,detail,modal)

    @C.Slot(object)
    def show_notification(self,notice):
        if getattr(self,'closing',False): return
        if notice.level=='CRITICAL' and self.engine is not None:
            self.engine.noise_gain=0.
            if self.audio_state=='running': self.stop()
        self.current_notice=notice
        text=notice.text(self.ui_language(),include_detail=False)
        self.notification_label.setText(text)
        self.report.appendPlainText(text)
        if notice.modal: Q.QMessageBox.warning(self,'Smart AutoPhase EQ',text)

    def refresh_notification(self):
        if self.current_notice is not None and hasattr(self,'notification_label'):
            self.notification_label.setText(self.current_notice.text(self.ui_language(),include_detail=False))

    def confirm(self,code,preview=''):
        message,action=message_text(code,self.ui_language())
        self.notify(code)
        text=f'[{code}] {message}\n{action}'
        if preview:
            text+=f'\n\n{preview}'
        return Q.QMessageBox.question(self,'Smart AutoPhase EQ',text,
            Q.QMessageBox.StandardButton.Yes|Q.QMessageBox.StandardButton.No,
            Q.QMessageBox.StandardButton.No)==Q.QMessageBox.StandardButton.Yes

    def export_support_report(self):
        engine=self.engine
        counters=engine.diagnostics() if engine else self.last_audio_counters
        report=render_support_report(
            (notice.code for notice in self.notices.history if notice.level!='INFO'),
            safe_audio=safe_audio_requested(),state=self.audio_state,counters=counters,
            last_stop_reason=(engine.stop_reason if engine else None) or self.last_audio_stop_reason,
        )
        if not self.confirm('SUPPORT_EXPORT_CONFIRM',report.strip()):
            return
        tr=self.language_ui.tr_text
        name,_=Q.QFileDialog.getSaveFileName(self,tr('Export support report…'),
                                          f'SmartAutoPhaseEQ-{VERSION}-support.json',tr('JSON report (*.json)'))
        if not name:
            return
        payload=report.encode('utf-8')
        output=C.QSaveFile(name)
        if not output.open(C.QIODevice.OpenModeFlag.WriteOnly):
            self.notify('SUPPORT_EXPORT_FAILED',modal=True)
            return
        if output.write(payload)!=len(payload):
            output.cancelWriting()
            self.notify('SUPPORT_EXPORT_FAILED',modal=True)
            return
        if not output.commit():
            self.notify('SUPPORT_EXPORT_FAILED',modal=True)
            return
        self.notify('SUPPORT_EXPORTED')

    def open_release_page(self):
        if self.confirm('RELEASE_PAGE_CONFIRM'):
            if not G.QDesktopServices.openUrl(C.QUrl(RELEASE_PAGE)):
                self.notify('RELEASE_PAGE_FAILED',modal=True)

    def poll_health(self,engine):
        active=set()
        if engine.clipping: active.add('CLIPPING')
        elif engine.frames<4 and engine.dsp.input_silent: active.add('WEAK_SIGNAL')
        trace=engine.coherent_snapshot()
        if trace is not None:
            band=(trace.f>=20)&(trace.f<=min(20000,trace.fs*.45))
            if np.count_nonzero(band&(trace.coh>=.6))<16: active.add('LOW_COHERENCE')
        for code in active-self.health_active: self.notify(code)
        self.health_active=active
        for field,code in (('input_gaps','INPUT_GAP'),('output_gaps','OUTPUT_UNDERRUN'),('queue_gaps','QUEUE_GAP'),
                           ('dsp_errors','DSP_BLOCK_DROPPED')):
            count=getattr(engine,field)
            now=time.monotonic()
            if count>self.health_counts.get(field,0) and now-self.health_last.get(code,float('-inf'))>=5:
                self.notify(code,str(count)); self.health_last[code]=now
            self.health_counts[field]=count

    def heading(self,text):
        w=Q.QLabel(text); w.setObjectName('heading'); return w

    def strip_title(self,text):
        label=Q.QLabel(text); label.setObjectName('stripTitle'); label.setAlignment(C.Qt.AlignmentFlag.AlignCenter); return label

    def ensure_distinct_channels(self, changed, other):
        if changed.value()!=other.value(): return
        candidate=next((v for v in range(other.minimum(),other.maximum()+1) if v!=changed.value()),None)
        if candidate is not None:
            blocker=C.QSignalBlocker(other); other.setValue(candidate); del blocker

    def open_auto_cross(self):
        if self.cross_wizard is None: self.cross_wizard=CrossWizard(self)
        self.cross_wizard.show(); self.cross_wizard.raise_(); self.cross_wizard.activateWindow()

    def open_settings(self,index):
        self.settings_tabs.setCurrentIndex(index); self.settings.show(); self.settings.raise_(); self.settings.activateWindow()

    def open_view_menu(self):
        menu=Q.QMenu(self)
        for label,mode in [('Transfer Function','tf'),('Impulse','impulse'),('Spectrum','rta'),('All plots','all')]:
            menu.addAction(label,lambda checked=False,m=mode:self.set_view(m))
        menu.addAction('Reset zoom',self.reset_zoom); menu.exec(self.cursor.mapToGlobal(self.cursor.rect().bottomLeft()))

    def open_spectrograph(self):
        if self.spectro is None:
            self.spectro=Q.QDialog(self); self.spectro.setWindowTitle('Live Spectrograph — MIC RMS/bin'); self.spectro.resize(840,430)
            layout=Q.QVBoxLayout(self.spectro)
            self.spectro_note=Q.QLabel('60 s history · newest at top · -100 to -20 dBFS RMS/bin · blank = no new FFT'); self.spectro_note.setWordWrap(True); layout.addWidget(self.spectro_note)
            graph=pg.PlotWidget(viewBox=ZoomInViewBox(FREQUENCY_VIEW),enableMenu=False); graph.setBackground('#121212'); layout.addWidget(graph,1)
            graph.setLabel('bottom','Frequency (Hz)'); graph.setLabel('left','Seconds ago')
            graph.getAxis('bottom').setTicks([[(float(np.log10(f)),f'{f/1000:g}k' if f>=1000 else f'{f:g}') for f in (31.5,63,125,250,500,1000,2000,4000,8000,16000)]])
            graph.setYRange(-60,0,padding=0); graph.getViewBox().disableAutoRange()
            self.spectro_image=pg.ImageItem(axisOrder='row-major'); graph.addItem(self.spectro_image)
            cmap=pg.ColorMap(np.array([0.,.25,.5,.75,1.]),np.array([[0,0,0,255],[27,30,110,255],[0,130,135,255],[245,188,35,255],[255,245,210,255]],dtype=np.ubyte))
            self.spectro_image.setLookupTable(cmap.getLookupTable(nPts=256)); self.spectro_grid=np.linspace(np.log10(20),np.log10(20000),384)
            self.spectro_data=np.full((120,384),np.nan,dtype=np.float32)
            self.spectro_image.setImage(self.spectro_data,autoLevels=False,levels=(-100,-20)); self.spectro_image.setRect(C.QRectF(np.log10(20),-60,3,60))
            bar=Q.QHBoxLayout(); layout.addLayout(bar); self.button(bar,'Clear history',self.clear_spectrograph)
            self.button(bar,'Reset zoom',lambda:graph.setXRange(*FREQUENCY_VIEW,padding=0))
            self.button(bar,'Close',self.spectro.hide)
        self.spectro.show(); self.spectro.raise_()

    def clear_spectrograph(self):
        if self.spectro is None:return
        self.spectro_data.fill(np.nan); self.spectro_last_slot=None; self.spectro_last_trace=None
        self.spectro_image.setImage(self.spectro_data,autoLevels=False,levels=(-100,-20))

    def update_spectrograph(self,now):
        if self.spectro is None or self.spectro.isHidden():return
        slot=int(now*2)
        if self.spectro_last_slot==slot:return
        step=min(120,slot-self.spectro_last_slot) if self.spectro_last_slot is not None else 1
        self.spectro_last_slot=slot
        self.spectro_data[:-step]=self.spectro_data[step:]; self.spectro_data[-step:]=np.nan
        e=self.engine; t=e.latest if self.audio_state=='running' and e and e.latest_epoch==e.input_epoch and not self.held and not e.clipping and not e.stop_event.is_set() else None
        if t is not None and t is not self.spectro_last_trace:
            try:self.spectro_data[-1]=spectrum_history_row(t.f,t.rta,t.fs,self.spectro_grid)
            except ValueError:pass
            self.spectro_last_trace=t
        self.spectro_image.setImage(self.spectro_data,autoLevels=False,levels=(-100,-20))

    def show_timer(self):
        self.timer_label.setVisible(self.timer_label.isHidden())

    def clear_rms(self,*_):
        self.rms_max=None
        self.rms_label.setText('Max RMS —'); self.rms_value.setText('—')

    def set_average_depth(self,text):
        if self.engine and self.audio_state=='running':
            self.audio_command('average',int(text))

    def set_hold(self,held):
        self.held=bool(held) and self.audio_state=='running'
        if self.held:
            self.noise_play.setChecked(False); self.set_noise(False)
            self.track_btn.setChecked(False)
            self.status.setText('HOLD — display frozen; generator muted')
        else:
            self.last=None;self.last_source=None
        self.hold_btn.setText('▶' if self.held else 'Ⅱ')
        self.sync_audio_buttons()

    def set_track(self,checked):
        self.track_at=0.
        if self.engine:
            self.engine.track_enabled=bool(checked) and not self.held
            self.engine._track_candidate=None

    def apply_delay_if_running(self):
        if self.audio_state=='running' and self.engine is not None and abs(self.delay.value()*self.engine.fs/1000-self.engine.dsp.delay)>=.0001: self.set_delay()

    def adjust_delay(self,step):
        if self.audio_state!='running': return
        self.delay.setValue(self.delay.value()+step); self.set_delay()

    def set_view(self,mode):
        self.hide_plot_cursor()
        visible={'tf':('phase','mag'),'rta':('rta',),'all':('phase','mag','coh','rta'),'impulse':()}[mode]
        self.visible_plots=visible
        for k,pane in self.panes.items(): pane.setVisible(k in visible)
        self.views.setExclusive(False)
        for k,button in self.view_buttons.items(): button.setChecked(k==mode)
        self.views.setExclusive(True)
        self.modes.setExclusive(False)
        self.real_mode.setChecked(mode!='impulse'); self.impulse_mode.setChecked(mode=='impulse')
        self.modes.setExclusive(True)
        self.impulse_pane.setVisible(mode!='rta')
        self.graph_split.setSizes({'tf':[145,315,330,0,0],'rta':[0,0,0,0,800],'all':[120,220,240,90,180],'impulse':[800,0,0,0,0]}[mode])
        self.redraw()

    def zoom_db(self,factor):
        vb=self.plots['mag'].getViewBox(); lo,hi=vb.viewRange()[1]; mid=(lo+hi)/2; half=float(np.clip((hi-lo)*factor/2,3,60)); vb.setYRange(mid-half,mid+half,padding=0)

    def sync_tf_frequency_range(self, source, limits):
        limits = list(limits)
        for kind in TF_PLOTS:
            view = self.plots[kind].getViewBox()
            if view is not source and view.viewRange()[0] != limits:
                view.setXRange(*limits, padding=0)
        if self.coh_view.viewRange()[0] != limits:
            self.coh_view.setXRange(*limits, padding=0)

    def reset_zoom(self):
        for kind, yrange in PLOT_LEVEL_RANGES.items():
            plot = self.plots[kind]
            plot.setXRange(*FREQUENCY_VIEW, padding=0)
            plot.setYRange(*yrange, padding=0)
        self.impulse.setXRange(*IMPULSE_VIEW, padding=0)

    def register_plot_cursor(self, plot, kind):
        pen = pg.mkPen('#839494', width=1, style=C.Qt.PenStyle.DashLine)
        label_style = {'color': '#ecf2f1', 'fill': '#222a2d'}
        vertical = pg.InfiniteLine(angle=90, pen=pen, label=' ', labelOpts=dict(label_style, position=.06))
        horizontal = pg.InfiniteLine(angle=0, pen=pen, label=' ', labelOpts=dict(label_style, position=.88))
        for line in (vertical, horizontal):
            line.setZValue(100)
            line.hide()
            plot.addItem(line, ignoreBounds=True)
        self.cursor_guides[kind] = vertical, horizontal
        viewport = plot.viewport()
        self.plot_viewports[viewport] = kind
        viewport.installEventFilter(self)
        plot.scene().sigMouseMoved.connect(lambda pos: self.read_cursor(kind, pos))

    def eventFilter(self, watched, event):
        if event.type() == C.QEvent.Type.Leave and self.hovered_plot is not None:
            if self.plot_viewports.get(watched) == self.hovered_plot:
                self.hide_plot_cursor()
        return super().eventFilter(watched, event)

    def hide_plot_cursor(self):
        self.hovered_plot = None
        self.cursor_log_frequency = None
        for vertical, horizontal in self.cursor_guides.values():
            vertical.hide()
            horizontal.hide()

    def move_plot_cursor(self, kind, position, x_label, y_label):
        self.hovered_plot = kind
        for key, (vertical, horizontal) in self.cursor_guides.items():
            active = key == kind
            linked = kind != 'impulse' and key in self.visible_plots
            vertical.setVisible(active or linked)
            horizontal.setVisible(active)
            if active or linked:
                vertical.setValue(position.x())
                vertical.label.setVisible(active)
            if active:
                vertical.label.setFormat(x_label)
                horizontal.setValue(position.y())
                horizontal.label.setFormat(y_label)

    def plot_reference_trace(self):
        if self.focus_names:
            return self.focus_names[0]
        current = self.list.currentItem()
        if current and current.isSelected() and current.checkState() == C.Qt.CheckState.Checked:
            row = self.list.row(current)
            if 0 <= row < len(self.traces):
                return self.traces[row]
        if self.live is not None:
            return self.live
        return next((trace for row, trace in enumerate(self.traces)
                     if self.list.item(row).checkState() == C.Qt.CheckState.Checked), None)

    def read_cursor(self,k,pos):
        g = self.impulse if k == 'impulse' else self.plots[k]
        vb = g.getViewBox()
        if not vb.sceneBoundingRect().contains(pos):
            if self.hovered_plot == k:
                self.hide_plot_cursor()
            return
        now=time.monotonic()
        if self.hovered_plot == k and now-self.last_cursor_at<.016: return
        self.last_cursor_at=now
        point = vb.mapSceneToView(pos)
        x, y = point.x(), point.y()
        if not np.isfinite([x, y]).all():
            return
        if k == 'impulse':
            self.move_plot_cursor(k, point, f'{x:+.2f} ms', f'{y:+.1f} %')
            self.cursor.setText(f'CURSOR    {x:+.2f} ms    {y:+.1f} %')
            return
        if not 0<=x<=5:
            self.hide_plot_cursor()
            return
        hz=10**x
        if not 20<=hz<=20000:
            self.hide_plot_cursor()
            return
        unit = {'mag': 'dB', 'phase': '°', 'coh': '%', 'rta': 'dBFS RMS'}[k]
        self.move_plot_cursor(k, point, f'{hz:,.1f} Hz', f'{y:.1f} {unit}')
        self.cursor_log_frequency = x
        self.update_cursor_readout(k, x)

    def refresh_plot_cursor(self, now):
        if self.hovered_plot in self.plots and self.cursor_log_frequency is not None and now-self.last_cursor_at >= .05:
            self.last_cursor_at = now
            self.update_cursor_readout(self.hovered_plot, self.cursor_log_frequency)

    def update_cursor_readout(self, k, x):
        hz = 10 ** x
        t = self.plot_reference_trace()
        if t is None or len(t.f)==0:
            self.cursor.setText(f'CURSOR    {hz:,.1f} Hz'); return
        j=int(np.clip(np.searchsorted(t.f,hz),0,len(t.f)-1))
        if j>0 and abs(t.f[j-1]-hz)<abs(t.f[j]-hz): j-=1
        trace_id = 'live' if t is self.live else next(
            (f't{i}' for i, trace in enumerate(self.traces) if trace is t), None)

        def plot_value(key, suffix, precision, dim=False):
            curve = self.curves.get((trace_id, key, 'dim') if dim else (trace_id, key))
            if curve is None:
                return None
            f, y = curve.getOriginalDataset()
            if f is None or y is None or not len(f) or not f[0] <= hz <= f[-1]:
                return None
            index = min(np.searchsorted(f, hz), len(f) - 1)
            if index and hz - f[index - 1] < f[index] - hz:
                index -= 1
            return f'{y[index]:+.{precision}f} {suffix}' if np.isfinite(y[index]) else None

        mag = plot_value('mag', 'dB', 2)
        if mag is None:
            faint_mag = plot_value('mag', 'dB', 2, dim=True)
            mag = f'{faint_mag} (low coherence)' if faint_mag else '— dB'
        phase = plot_value('phase', '°', 1)
        if phase is None:
            faint_phase=plot_value('phase','°',1,dim=True)
            phase=f'{faint_phase} (low coherence)' if faint_phase else '— °'
        coherence_pct = self.display_coherence(t)[j] * 100
        if k in ('mag', 'phase') and 'mag' in self.visible_plots:
            log_freq, displayed = self.coh_overlay.getOriginalDataset()
            if log_freq is not None and displayed is not None and len(log_freq) > 1 and log_freq[0] <= x <= log_freq[-1]:
                coherence_pct = np.interp(x, log_freq, displayed)
        rms=plot_value('rta','dBFS RMS',1) or '— dBFS RMS'
        self.cursor.setText(f'CURSOR    {hz:,.1f} Hz    {rms}' if k=='rta' else f'CURSOR    {hz:,.1f} Hz    {mag}    {phase}    Coh {coherence_pct:.0f} %')

    def update_meters(self,levels=None):
        for i,meter in enumerate(self.meters):
            value=float(levels[i]) if levels is not None else float('-inf')
            finite=np.isfinite(value)
            meter.setValue(int(np.clip((value+60)*10,0,600)) if finite else 0)
            self.levels[i].setText(f'{value:.0f}' if finite else '—')
        if levels is None:
            self.rms_value.setText('—'); return
        value=float(levels[1 if self.meter_source.currentText()=='MIC' else 0])
        if np.isfinite(value):
            self.rms_max=value if self.rms_max is None else max(self.rms_max,value)
            self.rms_value.setText(f'{value:.1f}'); self.rms_label.setText(f'Max RMS {self.rms_max:.1f}')
        else: self.rms_value.setText('—')

    def button(self,layout,label,fn):
        b=Q.QPushButton(label); b.clicked.connect(fn); layout.addWidget(b); return b
    def err(self,e,code=None):
        if code is None:
            code=getattr(e,'code',None)
        if code is None:
            text=str(e).casefold()
            code=('API_KEY_REQUIRED' if 'api key' in text else 'NO_DEVICE' if 'no dedicated audio' in text else
                  'SAMPLE_RATE_MISMATCH' if 'sample rate' in text else 'LOW_COHERENCE' if 'coheren' in text else
                  'WRONG_STATE' if any(s in text for s in ('start measurement','resume live','stop measurement','hold')) else 'OPERATION_FAILED')
        return self.notify(code,str(e),modal=True)
    def input_selected(self,*_):
        self.manual_input=True; self.manual_output=False; self.channels()

    def output_selected(self,*_):
        self.manual_output=True

    def auto_device_changed(self,enabled):
        if enabled:
            self.manual_input=False; self.manual_output=False; self.refresh(force=True)

    def nativeEvent(self,event_type,message):
        # Windows device-change notification; defer enumeration until idle.
        if sys.platform=='win32' and hasattr(self,'device_change_pending'):
            try:
                import ctypes
                from ctypes import wintypes
                msg=wintypes.MSG.from_address(int(message))
                if msg.message==0x0219 and msg.wParam in (7,0x8000,0x8004):
                    self.device_change_pending=True
            except (TypeError,ValueError,OSError): pass
        return super().nativeEvent(event_type,message)

    def refresh(self,force=False):
        if self.transport.state!=MeasurementState.IDLE or self.audio_fault or self.shutdown_pending is not None or time.monotonic()<self.restart_after: return
        self.last_device_scan=time.monotonic()
        try:
            hosts=sd.query_hostapis(); devs=sd.query_devices(); inputs=[]; outputs=[]
            for i,d in enumerate(devs):
                host=hosts[d['hostapi']]; name=host['name']
                if safe_audio_requested() and 'ASIO' in name.upper(): continue
                ni,no=int(d['max_input_channels']),int(d['max_output_channels'])
                if no>0 and ('ASIO' in name.upper() or 'WASAPI' in name.upper()):
                    outputs.append((i,no,name,d['name'],int(host.get('default_output_device',-1))==i))
                if ni>=2: inputs.append((i,ni,no,name,d['name'],int(host.get('default_input_device',-1))==i))
            signature=device_detection.signature(inputs,outputs)
            changed=signature!=self.device_signature
            if not changed and not force:
                if self.device_change_pending:
                    self.detect_note.setText('Windows device change detected. If the new interface is missing, restart this app to reload audio endpoints.')
                    self.device_change_pending=False
                return
            old=self.device.currentData(); oldrow=next((r for r in self.input_rows if old and r[0]==old[0]),None)
            self.input_rows=inputs; self.output_rows=outputs; self.device_signature=signature; self.device_change_pending=False
            inputs=sorted(inputs,key=device_detection.input_key)
            self.device.blockSignals(True); self.device.clear()
            for i,ni,no,h,name,default in inputs:
                self.device.addItem(f'{h} | {name} ({ni} in)',(i,ni,no,h))
            self.device.setCurrentIndex(-1)
            selected=None
            if oldrow and (self.manual_input or not self.auto_device.isChecked()):
                selected=next((r for r in inputs if (r[3],r[4])==(oldrow[3],oldrow[4])),None)
                if selected is None: self.manual_input=False; self.manual_output=False
            if selected is None and self.auto_device.isChecked():
                selected=device_detection.best_input(inputs)
                self.manual_output=False
            if selected:
                for i in range(self.device.count()):
                    if self.device.itemData(i)[0]==selected[0]: self.device.setCurrentIndex(i); break
            self.device.blockSignals(False)
            if not getattr(self,'connected',False):
                self.device.currentIndexChanged.connect(self.channels); self.connected=True
            self.channels()
            if not inputs: self.notify('NO_DEVICE')
        except Exception as e:
            self.device.blockSignals(False); self.detect_note.setText(f'Device scan: {e}'); logging.exception('Device enumeration failed')
            self.notify('NO_DEVICE',str(e))

    def channels(self,*_):
        d=self.device.currentData(); mx=d[1] if d else 2; self.ref.setMaximum(mx); self.mic.setMaximum(mx)
        old=self.output_device.currentData(); old_name=self.output_device.currentText(); host=d[3] if d else None
        row=next((r for r in self.input_rows if d and r[0]==d[0]),None)
        candidates,matched=device_detection.output_candidates(row,self.output_rows)
        input_only=self.manual_output and self.output_device.currentIndex()>=0 and old is None
        self.output_device.blockSignals(True); self.output_device.clear()
        for idx,n,h,name,default in candidates: self.output_device.addItem(name,(idx,n,h))
        self.output_device.addItem('Input only (external generator)',None)
        self.output_device.setCurrentIndex(-1)
        manual_matches=[x for x in candidates if old and x[2]==old[2] and x[3]==old_name]
        chosen=manual_matches[0][0] if self.manual_output and len(manual_matches)==1 else matched[0] if matched else None
        if input_only: self.output_device.setCurrentIndex(self.output_device.count()-1)
        else:
            for i in range(self.output_device.count()-1):
                if self.output_device.itemData(i)[0]==chosen: self.output_device.setCurrentIndex(i); break
        self.output_device.blockSignals(False); self.output_channels()
        if row:
            label=device_detection.vendor(row[4]) or row[4]
            self.detect_note.setText(f'Detected: {row[4]} | {host}'+(' · matched output' if matched else ' · select output if needed'))
            if self.audio_state=='idle': self.engine_name.setText(str(label).title()+' · TF 1')
        else:
            self.detect_note.setText('No dedicated 2-channel sound card detected. Connect the interface and allow Windows to recognize it. Manual input selection remains available.')

    def paired_output(self):
        d=self.output_device.currentData()
        return bool(d and self.output_route.currentData() and ((self.noise_output.value()-1)^1)<d[1])

    def output_channels(self,*_):
        d=self.output_device.currentData(); outputs=d[1] if d else 0
        idle=self.audio_state=='idle' and not self.audio_fault and self.shutdown_pending is None and time.monotonic()>=self.restart_after
        blocker=C.QSignalBlocker(self.noise_output)
        self.noise_output.setMaximum(max(1,outputs) if outputs else 2)
        del blocker
        self.output_device.setEnabled(idle and self.output_device.count()>0)
        self.noise_output.setEnabled(idle and outputs>0)
        self.output_route.setEnabled(idle and outputs>1 and ((self.noise_output.value()-1)^1)<outputs)
        if self.audio_state=='idle':
            if not outputs:
                note='Input only (external generator)' if self.output_device.currentIndex()>=0 else 'Select matching output'
            else:
                ch=self.noise_output.value(); partner=((ch-1)^1)+1
                note=f'OUT {ch} + REF OUT {partner} · Run, then On' if self.paired_output() else f'OUT {ch} · Run, then On'
            self.generator_note.setText(note)
        if d: self.output_device.setToolTip(self.output_device.currentText())

    def set_noise(self, playing):
        playing=bool(playing) and self.audio_state=='running' and not self.held and self.noise_play.isEnabled()
        engine=self.engine
        if playing and engine is not None and engine.noise_gain==0:
            approved=self.confirm('NOISE_CONFIRM')
            # A modal confirmation runs a nested Qt loop: the device may have
            # disappeared, or Stop may have run, while the dialog was open.
            playing=bool(approved and self.engine is engine and self.audio_state=='running'
                         and not self.held and not engine.stop_event.is_set()
                         and not engine._shutdown_requested and engine._pending_fault is None)
            if not playing:
                blocker=C.QSignalBlocker(self.noise_play); self.noise_play.setChecked(False); del blocker
        self.noise_play.setText('On' if playing else 'Off')
        if self.engine is not None:
            self.engine.noise_gain=10**(self.noise_level.value()/20) if playing else 0.
        if self.audio_state=='running' and self.engine and self.engine.generator_available:
            self.generator_note.setText('Playing pink noise' if playing else 'Muted · press On')

    def sync_audio_buttons(self):
        idle=self.transport.state==MeasurementState.IDLE and not self.audio_fault and self.shutdown_pending is None and not self.busy and time.monotonic()>=self.restart_after
        for w in self.controls+[self.refresh_btn,self.run_btn,self.demo_btn,self.auto_device]: w.setEnabled(idle)
        if idle: self.channels()
        running=self.audio_state=='running'
        self.stop_btn.setEnabled(running); self.engine_play.setEnabled(idle)
        capturing=self.transport.state==MeasurementState.CAPTURING
        self.hold_btn.setEnabled(running and not capturing); self.track_btn.setEnabled(running and not self.held and not capturing); self.route_btn.setEnabled(running and not self.held and not capturing)
        usable=not self.held and not capturing and self.audio_state in ('idle','running') and not self.busy
        self.capture_btn.setEnabled(usable and (self.live is not None or self.engine is not None))
        self.eq_btn.setEnabled(usable and (bool(self.traces) or self.live is not None))
        self.align_btn.setEnabled(usable and len(self.traces)>=2)
        self.average.setEnabled(not self.held and self.audio_state in ('idle','running'))
        for w in (self.find_btn,self.apply_btn,self.minus_btn,self.plus_btn,self.delay): w.setEnabled(running and not self.held and not capturing)
        self.noise_play.setEnabled(running and not self.held and self.engine is not None and getattr(self.engine,'generator_available',False))
        self.engine_led.setStyleSheet('color:'+('#36d13c' if running and not self.held else '#d8b04b' if self.held else '#686f73'))
        self.engine_name.setText('TF 1 · HOLD' if self.held else 'TF 1 · DEMO' if running and getattr(self,'demo',False) else ((device_detection.vendor(self.device.currentText()) or 'TF 1').title() if self.device.currentData() else 'TF 1'))

    def start(self,demo):
        if self.transport.state!=MeasurementState.IDLE or self.audio_fault or self.shutdown_pending is not None or time.monotonic()<self.restart_after or self.engine is not None: return
        if self.busy:return self.err('Wait for the current background operation to finish','JOB_BUSY')
        self.audio_state='starting'; self.sync_audio_buttons()
        eng=None
        try:
            d=self.device.currentData()
            acquisition(int(self.fs.currentText()),int(self.n.currentText()))
            if not demo and d is None: raise ValueError('No dedicated audio interface selected. Connect the sound card or choose input in Config.')
            if not demo and self.ref.value()==self.mic.value(): raise ValueError('REF and MIC must differ')
            if not demo and 'ASIO' in d[3].upper() and not self.asio_confirmed:
                if not self.confirm('ASIO_CONFIRM'): return
                self.asio_confirmed=True
            self.confirm_pair.setChecked(False)
            output=self.output_device.currentData()
            noise_output=self.noise_output.value()-1 if not demo and output else None
            eng=AudioEngine(int(self.fs.currentText()),int(self.n.currentText()))
            eng.dsp.average_depth=int(self.average.currentText()); self.clear_rms(); self.held=False; self.started_at=time.monotonic(); self.elapsed=0.
            logging.info('Audio start demo=%s host=%s fs=%s fft=%s noise=%s REF=%s MIC=%s',demo,d[3] if d and not demo else '-',self.fs.currentText(),self.n.currentText(),noise_output is not None,self.ref.value(),self.mic.value())
            self.route_note.setText(f'REF input {self.ref.value()} / MIC input {self.mic.value()}. Run Check routing with broadband signal present.')
            eng.start(None if demo else d[0],self.ref.value()-1,self.mic.value()-1,demo,noise_output=noise_output,noise_pair=self.paired_output(),output_device=output[0] if noise_output is not None else None)
            if eng.stream is not None: logging.info('Opened stream: sample rate=%s latency=%s',eng.stream.samplerate,eng.stream.latency)
            self.engine=eng; self.demo=demo; self.live=None; self.last=None; self.delay.setValue(0); self.audio_state='running'; self.clear_eq()
            self.last_source=None
            self.health_active.clear(); self.health_counts.clear(); self.health_last.clear()
            self.noise_play.setEnabled(noise_output is not None)
            self.generator_note.setText('Demo · no output' if demo else 'Muted · press On' if eng.generator_available else 'Stop, select output')
            self.status.setText('DEMO — synthetic signal' if demo else 'LIVE — hardware input')
        except Exception as e:
            logging.error('Audio start failed: type=%s',type(e).__name__)
            if eng is not None:
                if eng.stop_reason is None:
                    try: eng.stop()
                    except AppError as error: logging.warning('Audio startup cleanup returned %s',error.code)
                self.record_audio_shutdown(eng,reset_streak=False)
            self.engine=None; self.audio_state='idle'; self.restart_after=time.monotonic()+3
            code=getattr(e,'code',None) or ('NO_DEVICE' if not demo and d is None else 'SAMPLE_RATE_MISMATCH' if 'sample rate' in str(e).lower() else 'AUDIO_START')
            self.notify(code,type(e).__name__,modal=True)
        finally:
            if self.audio_state=='starting': self.audio_state='idle'
            self.sync_audio_buttons()

    def stop(self):
        if self.audio_state!='running' or self.engine is None: return
        was_held=self.held
        self.audio_state='stopping'; self.sync_audio_buttons()
        eng=self.engine; snapshot=eng.coherent_snapshot(); valid=snapshot is not None and not was_held and not eng.stream_error and not eng.callback_fault
        if valid: self.live=self.calibrated(snapshot); self.last=self.live
        self.held=False; self.hold_btn.setChecked(False); self.hold_btn.setText('Ⅱ'); self.track_btn.setChecked(False); eng.track_enabled=False
        self.elapsed=time.monotonic()-self.started_at if self.started_at is not None else 0.; self.started_at=None
        self.noise_play.setChecked(False); self.noise_play.setEnabled(False)
        eng.noise_gain=0.
        self.status.setText('Stopping audio — waiting for driver')
        # Demo has no native driver calls. Keep its synchronous teardown for
        # the smoke test; real devices must never block the Qt event loop.
        if self.demo:
            self.finish_audio_stop(eng,valid,self.wait_audio_stop(eng))
            return
        done=threading.Event()
        outcome=[]
        self._stop_job=(eng,valid,done,outcome)
        def stop_worker():
            try:
                outcome.append(self.wait_audio_stop(eng))
            finally:
                done.set()
        threading.Thread(target=stop_worker,name='ui-audio-stop',daemon=True).start()

    @staticmethod
    def wait_audio_stop(eng):
        try:
            logging.info('Audio stop')
            eng.stop()
            return True
        except Exception as error:
            logging.warning('Audio stop returned %s',getattr(error,'code',type(error).__name__))
            return False

    def finish_audio_stop(self,eng,valid,ok):
        valid=bool(valid and ok)
        if self.record_audio_shutdown(eng):
            valid=False
        self.engine=None; self.audio_state='idle'; self.restart_after=time.monotonic()+3
        self.status.setText('Audio fault — restart application' if self.audio_fault else
                            'Driver shutdown pending — Run locked' if self.shutdown_pending is not None else
                            'Stopped — driver cooldown (3 s)')
        self.update_meters(); self.sync_audio_buttons()
        if not valid:
            self.live=None; self.last=None; self.clear_eq(); self.redraw()
        if valid and self.live is not None and self.auto_review.isChecked() and not getattr(self,'closing',False) and not self._close_after_stop:
            self.review_live()

    def record_audio_shutdown(self,engine,*,reset_streak=True):
        self.last_audio_stop_reason=engine.stop_reason
        self.last_audio_counters=engine.diagnostics()
        pending=not engine.shutdown_finished.is_set()
        if pending:
            self.shutdown_pending=engine
        if not engine.shutdown_errors and not pending:
            if reset_streak: self.shutdown_failures=0
            return False
        self.shutdown_failures+=1
        self.audio_fault=self.shutdown_failures>=SHUTDOWN_ERROR_LIMIT
        code='AUDIO_STOP_LIMIT' if self.audio_fault else 'AUDIO_STOP_PENDING' if pending else 'AUDIO_STOP'
        self.notify(code, str(self.last_audio_stop_reason), modal=self.audio_fault)
        self.report.setPlainText(f'[{code}] stop_reason={self.last_audio_stop_reason}')
        return True

    def audio_command(self,kind,value=None):
        if self.audio_state!='running' or not self.engine: return self.err('Start measurement first')
        if self.held or self.transport.state==MeasurementState.CAPTURING: return self.err('Action blocked during Hold/Capture','WRONG_STATE')
        try: self.engine.commands.put_nowait((kind,value))
        except queue.Full: self.notify('COMMAND_BUSY')

    def apply_wiring_preset(self):
        if self.audio_state!='idle' or self.audio_fault or time.monotonic()<self.restart_after: return
        out=self.output_device.currentData()
        if not out or out[1]<2: return self.err('Connect a matching two-channel output device first')
        if Q.QMessageBox.question(self,'Loopback wiring','Confirm: IN 1 = measurement microphone; OUT 1 connects to line IN 2 (no phantom power); OUT 2 connects to loudspeaker. Turn down the loudspeaker level. Set this routing?')!=Q.QMessageBox.StandardButton.Yes:return
        blockers=[C.QSignalBlocker(self.ref),C.QSignalBlocker(self.mic)]; self.ref.setValue(2); self.mic.setValue(1); blockers.clear(); self.noise_output.setValue(2); self.output_route.setCurrentIndex(0)
        self.noise_level.setValue(-10); self.confirm_pair.setChecked(False); self.live=None; self.last=None; self.clear_eq()
        self.route_note.setText('Preset applied. Generator remains muted until Run then On.')

    def swap_channels(self):
        if self.audio_state!='idle' or self.audio_fault or time.monotonic()<self.restart_after: return
        a,b=self.ref.value(),self.mic.value(); blockers=[C.QSignalBlocker(self.ref),C.QSignalBlocker(self.mic)]; self.ref.setValue(b); self.mic.setValue(a); blockers.clear()
        self.confirm_pair.setChecked(False); self.live=None; self.last=None; self.clear_eq()
        self.route_note.setText(f'REF = input {b}; MIC = input {a}. Verify cables before Run. Saved traces are unchanged.')

    def check_routing(self): self.audio_command('route')

    def check_loopback(self):
        if self.audio_state!='running' or self.held or getattr(self,'demo',False):return self.notify('WRONG_STATE',modal=True)
        if self.confirm('LOOPBACK_CONFIRM'):self.audio_command('loopback')

    def find(self): self.audio_command('find')
    def set_delay(self):
        if self.engine: self.audio_command('delay',self.delay.value()*self.engine.fs/1000)
        else: self.err('Start measurement first')
    def reset_average(self): self.audio_command('reset')
    def tick(self):
        now=time.monotonic()
        if self._stop_job is not None:
            eng,valid,done,outcome=self._stop_job
            if done.is_set():
                self._stop_job=None
                self.finish_audio_stop(eng,valid,bool(outcome and outcome[0]))
        if self.shutdown_pending is not None and self.shutdown_pending.shutdown_finished.is_set():
            self.last_audio_counters=self.shutdown_pending.diagnostics()
            self.shutdown_pending=None
            self.restart_after=max(self.restart_after,now+3)
        if self._close_after_stop and self.audio_state=='idle' and self.shutdown_pending is None:
            self.close()
            return
        self.update_spectrograph(now)
        if self.audio_state=='idle' and not self.audio_fault and self.shutdown_pending is None and now>=self.restart_after and (now-self.last_device_scan>=5 or self.device_change_pending and now-self.last_device_scan>=1): self.refresh()
        seconds=int(now-self.started_at if self.started_at is not None else self.elapsed)
        if not self.timer_label.isHidden(): self.timer_label.setText(f'{seconds//60:02d}:{seconds%60:02d}')
        if self.audio_state=='idle' and not self.audio_fault and self.shutdown_pending is None and self.restart_after and now>=self.restart_after:
            self.restart_after=0.; self.sync_audio_buttons(); self.status.setText('Ready — stopped')
        if self.audio_state=='running' and self.engine:
            e=self.engine
            try:
                while True:
                    kind,value=e.results.get_nowait()
                    if self.cross_wizard is not None and self.cross_wizard.isVisible(): self.cross_wizard.audio_result(kind,value)
                    if kind=='cross_reset': self.live=None; self.last=None; self.clear_eq()
                    elif kind=='error': self.notify(getattr(value,'code','OPERATION_FAILED'),str(value))
                    elif kind=='track_status': self.track_btn.setToolTip(str(value))
                    elif kind=='average': self.last=None; self.live=None; self.clear_eq()
                    elif kind=='loopback':
                        self.report.setPlainText(json.dumps(value,indent=2,ensure_ascii=False));self.notify('LOOPBACK_RESULT')
                    elif kind in ('route','negative_delay'):
                        lag,quality=value; ms=lag*1000/e.fs
                        note=f'Raw MIC relative to REF: {ms:+.3f} ms | correlation {quality:.3f}. No compensation changed.'
                        if ms<-.2: note+=' MIC arrives before REF. Verify REF/MIC channel routing or delay in reference path. If intentional, enter signed delay manually.'
                        else: note+=' Positive delay means MIC arrives after REF.'
                        self.route_note.setText(note); self.report.setPlainText(note); logging.info('Routing check: %s',note)
                        self.notify('NEGATIVE_DELAY' if ms<-.2 else 'ROUTING_CHECK',f'{ms:+.3f} ms; correlation={quality:.3f}',modal=kind=='negative_delay')
                    else:
                        lag,quality=value; self.delay.setValue(lag*1000/e.fs); self.live=None; self.last=None; self.clear_eq(); self.report.setPlainText(f'Delay: {self.delay.value():.3f} ms'+(f' | correlation {quality:.3f}' if quality is not None else ''))
                        self.notify('DELAY_FOUND',f'{self.delay.value():.3f} ms')
            except queue.Empty: pass
            if e.stop_event.is_set():
                reason=str(e.stop_reason)
                logging.error('Audio interrupted: reason=%s diagnostics=%s',reason,e.diagnostics())
                code=e.failure_code or 'DEVICE_LOST'
                self.stop(); self.status.setText('Audio interrupted — see report')
                self.report.appendPlainText(f'[{code}] stop_reason={reason}')
                self.notify(code,reason,modal=True)
                return
            if self.track_btn.isChecked() and not self.held and not e.clipping and now-self.track_at>=2.5:
                self.track_at=now
                try: e.commands.put_nowait(('track',None))
                except queue.Full: pass
            if now-self.last_meter_at>=.15:
                self.last_meter_at=now
                self.poll_health(e)
                self.status.setText(f"{'HOLD' if self.held else 'DEMO' if self.demo else 'LIVE'} | REF {e.levels[0]:.1f} dBFS | MIC {e.levels[1]:.1f} dBFS | FFT {e.frames} | IN gaps {e.input_gaps} | OUT gaps {e.output_gaps} | Queue {e.queue_gaps}"+(' | CLIP!' if e.clipping else ''))
                self.update_meters(e.levels)
                if e.frames<4 and not self.held:
                    self.impulse_note.setText('Waiting for continuous REF/MIC signal and averaging')
                if e.output_gaps or e.input_gaps or e.queue_gaps:
                    self.status.setToolTip('IN gaps reset measurement; OUT gaps indicate generator underruns. Use native sample rate and check driver / USB connection.')
            if now-self.last_health_log>=5:
                self.last_health_log=now
                logging.info('Audio health: frames=%s ref=%.1f mic=%.1f input_gaps=%s output_gaps=%s queue_gaps=%s queue_depth=%s callback_max_ms=%.3f callback_slow=%s callback_max_interval_ms=%.3f last_output_gap=%s',e.frames,*e.levels,e.input_gaps,e.output_gaps,e.queue_gaps,e.blocks.qsize(),e.callback_max_ms,e.callback_slow,e.callback_max_interval_ms,e.output_last_gap_status)
        try:
            while True:
                callback,ok,result=self.jobs.get_nowait(); self.busy=False; self.sync_audio_buttons()
                if getattr(self,'closing',False): continue
                if ok: callback(result)
                else: self.err(result)
        except queue.Empty: pass
    def display_coherence(self, trace):
        """Use the classic coherence for plots after the FFT has warmed up."""
        if trace.coh_raw is None:
            return trace.coh
        if trace is self.live and self.engine is not None and self.engine.frames < 4:
            return trace.coh
        return trace.coh_raw

    def render_live_frame(self):
        engine = self.engine
        if self.audio_state != 'running' or self.held or engine is None:
            return
        now=time.monotonic()
        # Keep the renderer at its 16 ms cadence. Audio gaps are reported by
        # the health monitor, not hidden by changing the display frame rate.
        if self.render_timer.interval()!=LIVE_RENDER_INTERVAL_MS:
            self.render_timer.setInterval(LIVE_RENDER_INTERVAL_MS)
        current = engine.latest if engine.latest_epoch == engine.input_epoch else None
        if current is not self.last_source:
            self.last_source = current
            self.live = self.last = self.calibrated(current)
            self.redraw(live_only=True)
        elif self.stable_display.isChecked() and self.render_transition.moving(now):
            self.render_transition.draw(now,self.render_curves)
            self.refresh_plot_cursor(now)

    def live_transition_duration(self, minimum_interval=0.):
        hop_seconds = self.engine.dsp.hop / self.engine.fs
        interval = max(hop_seconds, minimum_interval)
        motion_scale = 1.0 + min(int(self.average.currentText()), 16) / 10.0
        return float(np.clip(interval * motion_scale, .20, 2.0))

    def set_curve_data(self, curve, kind, frequencies, values, coherence, faint_curve=None, live_key=None):
        bands = self.smoothing[kind].currentData() if kind in self.smoothing else 0
        phase = kind == 'phase'
        gated = kind in ('phase', 'mag')
        threshold = self.plot_coherence.value() / 100
        confidence=np.clip(np.nan_to_num(coherence,nan=0.),0,1) if gated else coherence
        points=3072
        regular_grid = bool(bands and len(frequencies)>1)
        curve.regular_grid = regular_grid
        if faint_curve is not None: faint_curve.regular_grid = regular_grid
        if regular_grid:
            grid = self.octave_grids.get(kind)
            if grid is None or not grid.matches(frequencies, bands, points):
                grid = self.octave_grids[kind] = OctaveGrid(frequencies, bands, points)
            frequencies,values,confidence=octave_smooth(frequencies,values,confidence,bands,kind,grid=grid)
        animate = live_key is not None and self.stable_display.isChecked()
        if animate:
            now=time.monotonic()
            if gated:
                valid = np.isfinite(values) & (confidence > 0)
                if threshold > 0:
                    confidence = self.display_average.apply(
                        (*live_key, 'confidence'), frequencies, np.where(valid, confidence, np.nan), now
                    )
                values = np.where(valid, values, np.nan)
            values = self.display_average.apply(
                live_key, frequencies, values, now, phase, power=kind in ('mag', 'rta')
            )
        if gated and (threshold > 0 or not animate):
            strong,dim=split_confidence(values,confidence,threshold,self.clarity.value() if faint_curve is not None else 0)
        else: strong,dim=values,None
        if animate:
            duration = self.live_transition_duration()
            self.render_transition.submit(live_key,curve,frequencies,strong,now,phase,duration=duration)
            if faint_curve is not None and dim is not None:
                self.render_transition.submit((*live_key,'dim'),faint_curve,frequencies,dim,now,phase,duration=duration)
            return
        if phase:
            strong=break_phase_wrap(strong)
            if dim is not None: dim=break_phase_wrap(dim)
        if faint_curve is not None: faint_curve.setData(frequencies,dim if dim is not None else np.full_like(strong,np.nan))
        curve.setData(frequencies,strong)

    def redraw(self,*_,live_only=False):
        if not live_only or self.live is None: self.display_average.clear(); self.render_transition.clear(); self.display_context=None
        if self.live is not None:
            context=(self.live.fs,self.live.delay_samples,len(self.live.f),self.engine.input_epoch if self.engine else None)
            if context!=self.display_context: self.display_average.clear(); self.render_transition.clear(); self.display_context=context
        entries=[]
        if self.live is not None: entries.append(('live',self.live))
        for i,t in enumerate(() if live_only else self.traces):
            item=self.list.item(i)
            if item is not None and item.checkState()==C.Qt.CheckState.Checked: entries.append((f't{i}',t))
        if self.focus_names is not None: entries=[(ident,t) for ident,t in entries if any(t is focus for focus in self.focus_names)]
        desired={key for key in self.curves if live_only and key[0] != 'live'}
        show_dim = self.plot_coherence.value() > 0 and self.clarity.value() > 0
        for id,t in entries:
            color = LIVE_TRACE_COLOR if id == 'live' else t.color
            width = 2 if id == 'live' else 1.5
            positive = slice(np.searchsorted(t.f, 0, side='right'), None)
            coherence = self.display_coherence(t)
            for k,g in self.plots.items():
                if k not in self.visible_plots:
                    continue
                key=(id,k); desired.add(key); y=coherence*100 if k=='coh' else getattr(t,k)
                if k=='phase':
                    if self.phase_reference is not None: y=(y+360*t.f*(self.phase_reference-t.delay_samples/t.fs)+180)%360-180
                if key not in self.curves:
                    self.curves[key] = frequency_curve(g, pg.mkPen(color, width=width), k)
                elif not live_only:
                    self.curves[key].setPen(pg.mkPen(color, width=width))
                faint_curve = None
                if k in ('mag','phase') and show_dim:
                    faint_key = (id, k, 'dim')
                    desired.add(faint_key)
                    faint_color = pg.mkColor(color)
                    faint_color.setAlpha(115)
                    if faint_key not in self.curves:
                        self.curves[faint_key] = frequency_curve(g, pg.mkPen(faint_color, width=1.25), k)
                        self.curves[faint_key].setZValue(-1)
                    elif not live_only:
                        self.curves[faint_key].setPen(pg.mkPen(faint_color, width=1.25))
                    faint_curve = self.curves[faint_key]
                if k=='rta':
                    if t.synthetic or t.positions>1: self.curves[key].setData([],[]); continue
                    try: ff,yy=spectrum_values(t.f,t.rta,t.fs,self.rta_bands.currentData())
                    except ValueError: self.curves[key].setData([],[]); continue
                    self.set_curve_data(self.curves[key],k,ff,yy,np.ones(len(ff)),live_key=key if live_only and id=='live' else None)
                else:
                    self.set_curve_data(self.curves[key], k, t.f[positive], y[positive], coherence[positive], faint_curve, live_key=key if live_only and id=='live' else None)
        if self.preview and not live_only:
            t,filters=self.preview; d,ph=eq_curve(t.f,t.fs,filters); mask=t.f>0
            coherence = self.display_coherence(t)
            for k,y in [('mag',t.mag+d),('phase',(t.phase+ph+180)%360-180)]:
                if k not in self.visible_plots:
                    continue
                if k=='phase':
                    if self.phase_reference is not None: y=(y+360*t.f*(self.phase_reference-t.delay_samples/t.fs)+180)%360-180
                key=('preview',k); desired.add(key)
                if key not in self.curves: self.curves[key]=frequency_curve(self.plots[k], pg.mkPen('#ffffff',width=2,style=C.Qt.PenStyle.DashLine), k)
                self.set_curve_data(self.curves[key], k, t.f[mask], y[mask], coherence[mask])
        for key in set(self.curves)-desired: self.plots[key[1]].removeItem(self.curves.pop(key))
        self.update_auxiliary(live_only)
        now = time.monotonic()
        if self.render_transition.moving(now):
            self.render_transition.draw(now, self.render_curves)
        self.refresh_plot_cursor(now)

    def update_auxiliary(self,live_only=False):
        t = self.plot_reference_trace()
        if t is None:
            self.coh_overlay.setData([],[]); self.impulse_curve.setData([],[]); self.impulse_note.setText('No valid transfer function'); return
        if live_only and t is not self.live:
            return
        animate = live_only and t is self.live and self.stable_display.isChecked()
        now = time.monotonic()
        if 'mag' in self.visible_plots:
            coherence = self.display_coherence(t)
            mask=(t.f>=20)&(t.f<=20000)&np.isfinite(coherence)
            f=t.f[mask]; values=coherence[mask]*100
            if len(f)>1:
                # Keep narrow coherence dips visible; Stable display already averages over time.
                points=3072
                grid=np.linspace(np.log10(f[0]),np.log10(f[-1]),points)
                values=np.interp(grid,np.log10(f),values)
                if animate:
                    values = self.display_average.apply('coherence-overlay', grid, values, now)
                    self.render_transition.submit('coherence-overlay', self.coh_overlay, grid, values, now,
                                                  duration=self.live_transition_duration())
                else:
                    self.coh_overlay.setData(grid,values)
            else:
                self.render_transition.discard('coherence-overlay')
                self.coh_overlay.setData([],[])
        if self.impulse_pane.isHidden() or (live_only and now-self.last_impulse_at<.5): return
        self.last_impulse_at=now
        ms,y=impulse_preview(t)
        plotted_ms,plotted_y=ms,y
        if animate and len(ms):
            self.render_transition.submit('impulse-preview', self.impulse_curve, plotted_ms, plotted_y, now,
                                          duration=self.live_transition_duration(minimum_interval=.5))
        else:
            self.render_transition.discard('impulse-preview')
            self.impulse_curve.setData(plotted_ms,plotted_y)
        self.impulse_curve.setPen(pg.mkPen(LIVE_TRACE_COLOR if t is self.live else t.color, width=1.5))
        self.impulse_note.setText(t.name+f' | compensation {t.delay_samples*1000/t.fs:+.3f} ms · residual peak {ms[np.argmax(abs(y))]:+.3f} ms (estimate)' if len(ms) else 'Insufficient coherent data for impulse preview')
        if t.positions>1:self.impulse_note.setText(self.language_ui.tr_text('Magnitude-only position average; no phase or impulse'))
    def trace_menu(self):
        menu=Q.QMenu(self)
        menu.addAction('Show all traces',lambda:self.set_all_trace_visibility(True))
        menu.addAction('Hide all traces',lambda:self.set_all_trace_visibility(False))
        menu.addAction('Select all',self.list.selectAll)
        menu.addAction('Clear selection',self.list.clearSelection)
        menu.exec(self.list.mapToGlobal(self.list.rect().topRight()))

    def trace_context_menu(self, position):
        item = self.list.itemAt(position)
        if item is None:
            return
        row = self.list.row(item)
        menu = Q.QMenu(self)
        menu.addAction(self.language_ui.tr_text('Change color…'), lambda: self.choose_trace_color(row))
        menu.exec(self.list.viewport().mapToGlobal(position))

    def choose_trace_color(self, row=None):
        row = self.list.currentRow() if row is None else row
        if not 0 <= row < len(self.traces):
            return
        trace = self.traces[row]
        title = self.language_ui.tr_text('Trace color')
        color = Q.QColorDialog.getColor(pg.mkColor(trace.color), self, title)
        if color.isValid() and trace.color != color.name():
            trace.color = color.name()
            self.list.item(row).setForeground(color)
            self.dirty=True

    def set_all_trace_visibility(self,visible):
        self.list.blockSignals(True)
        try:
            for i in range(self.list.count()):self.list.item(i).setCheckState(C.Qt.CheckState.Checked if visible else C.Qt.CheckState.Unchecked)
        finally:self.list.blockSignals(False)
        self.clear_analysis()

    def add_trace(self,t):
        self.traces.append(t); self.dirty=True; item=Q.QListWidgetItem(f'[{t.role}] {t.name}'); item.setForeground(pg.mkColor(t.color)); item.setToolTip(f'{t.name} | {t.role}'); item.setFlags(item.flags()|C.Qt.ItemFlag.ItemIsUserCheckable); item.setCheckState(C.Qt.CheckState.Checked); self.list.addItem(item); self.redraw(); self.sync_audio_buttons()
    def capture(self):
        if self.held or self.transport.state not in (MeasurementState.IDLE,MeasurementState.RUNNING): return self.err('Resume live measurement before capture','WRONG_STATE')
        if self.engine and self.engine.clipping: return self.notify('CLIPPING',modal=True)
        if self.engine and self.engine.dsp.input_silent: return self.notify('WEAK_SIGNAL',modal=True)
        t=self.calibrated(self.engine.coherent_snapshot()) if self.engine else self.live
        if t is None or (self.engine and (self.engine.frames<4 or self.engine.clipping or self.engine.stop_event.is_set())) or np.count_nonzero((t.f>=20)&(t.f<=20000)&analysis_bins(t,phase=True,min_coherence=.6))<16: return self.err('Wait for valid coherent REF/MIC measurement (4+ FFT frames)')
        # Freeze the checked trace before opening the naming dialog.
        snapshot=t.clone(t.name,t.color)
        if len(self.traces)>=200:return self.err('200 trace limit','CAPTURE_LIMIT')
        previous=self.transport.state; self.transport.enter(MeasurementState.CAPTURING); self.sync_audio_buttons()
        try:
            tr=self.language_ui.tr_text
            name,ok=Q.QInputDialog.getText(self,tr('Capture'),tr('Name'),text=f"{'DEMO ' if getattr(self,'demo',False) else ''}{self.role.currentText()} {len(self.traces)+1}")
            if ok and name.strip() and self.transport.state==MeasurementState.CAPTURING:
                t=snapshot.clone(name.strip(),COLORS[len(self.traces)%len(COLORS)]); t.role=self.role.currentText(); t.synthetic=bool(getattr(self,'demo',False))
                self.add_trace(t); self.list.clearSelection(); self.list.setCurrentRow(len(self.traces)-1)
                if self.auto_review.isChecked(): self.system_analysis()
        finally:
            if self.transport.state==MeasurementState.CAPTURING: self.transport.enter(previous)
            self.sync_audio_buttons()
    def rename(self):
        i=self.list.currentRow()
        if i<0:return
        name,ok=Q.QInputDialog.getText(self,'Rename','Name',text=self.traces[i].name)
        if ok and name.strip(): self.dirty=True; self.traces[i].name=name.strip(); self.list.item(i).setText(f'[{self.traces[i].role}] {name.strip()}'); self.clear_analysis()
    def delete(self):
        if self.list.selectedItems(): self.dirty=True
        for i in sorted([self.list.row(x) for x in self.list.selectedItems()],reverse=True): self.traces.pop(i); self.list.takeItem(i)
        self.clear_eq(); self.redraw(); self.sync_audio_buttons()
    def save(self):
        p,_=Q.QFileDialog.getSaveFileName(self,'Save project','','Smart EQ (*.npz)')
        if p:
            try:
                storage.save(p if p.lower().endswith('.npz') else p+'.npz',self.traces)
                self.dirty=False
                return True
            except Exception as e:self.err(e,getattr(e,'code','FILE_WRITE'))
        return False
    def load(self):
        p,_=Q.QFileDialog.getOpenFileName(self,'Open project','','Smart EQ (*.npz)')
        if p:
            try:
                ts=storage.load(p)
                for t in ts:
                    if not pg.mkColor(t.color).isValid(): raise AppError('FILE_INVALID','Invalid trace color')
                if self.dirty and not self.confirm('REPLACE_UNSAVED'): return
                self.confirm_pair.setChecked(False); self.traces=[]; self.list.clear(); self.clear_eq()
                for t in ts:self.add_trace(t)
                self.dirty=False
                if any(not t.source_known for t in ts): self.notify('CSV_PROVENANCE')
            except Exception as e:self.err(e,getattr(e,'code','FILE_INVALID'))
    def chosen(self):
        i=self.list.currentRow(); t=self.traces[i] if i>=0 else self.live
        if t is None: raise AppError('NO_TRACE','Select or capture a measurement first')
        return t
    def export(self):
        try:
            t=self.chosen(); p,_=Q.QFileDialog.getSaveFileName(self,'Export trace','','CSV (*.csv)')
            if p:
                with open(p if p.endswith('.csv') else p+'.csv','w',newline='',encoding='utf-8') as f:
                    w=csv.writer(f); w.writerow(['frequency_hz','magnitude_db','phase_deg','coherence','rta_dbfs','measurement_delay_samples','sample_rate','synthetic','source_known','role','calibration','positions','coh_raw','n_eff','snr_db'])
                    optional=[getattr(t,key) if getattr(t,key) is not None else ['']*len(t.f) for key in ('coh_raw','n_eff','snr_db')]
                    w.writerows(zip(t.f,t.mag,t.phase,t.coh,t.rta,[t.delay_samples]*len(t.f),[t.fs]*len(t.f),[int(t.synthetic)]*len(t.f),[int(t.source_known)]*len(t.f),[t.role]*len(t.f),[t.calibration]*len(t.f),[t.positions]*len(t.f),*optional))
        except Exception as e:self.err(e)
    def clear_eq(self):
        self.filters=[]; self.preview=None; self.clear_analysis(); self.redraw()

    def clear_analysis(self,*_):
        for k,item in self.analysis_regions: self.plots[k].removeItem(item)
        self.analysis_regions=[]; self.phase_reference=None; self.focus_names=None; self.preview=None; self.filters=[]
        if hasattr(self,'cursor'): self.cursor.setText('CURSOR     — Hz      — dB      — °')
        self.redraw()

    def assign_role(self):
        if self.list.selectedItems(): self.dirty=True
        for item in self.list.selectedItems():
            t=self.traces[self.list.row(item)]; t.role=self.role.currentText(); item.setText(f'[{t.role}] {t.name}')
        self.clear_analysis()

    def load_case(self):
        if self.engine: return self.err('Stop measurement first')
        ts=advisor.synthetic_case(self.scenario.currentText())
        if len(self.traces)+len(ts)>200: return self.err('200 trace limit')
        self.live=None; self.last=None; self.clear_eq(); self.list.clearSelection()
        first=len(self.traces)
        for t in ts: self.add_trace(t)
        for i in range(first,len(self.traces)): self.list.item(i).setSelected(True)
        self.confirm_pair.setChecked(True)
        self.system_analysis()

    def selected_system(self):
        analysis_range(self.lo.value(),self.hi.value(),int(self.fs.currentText()),self.target.value())
        rows=sorted(self.list.row(x) for x in self.list.selectedItems())
        if rows: return [self.traces[i] for i in rows]
        if self.live is not None:
            if self.engine and (self.engine.frames<4 or self.engine.clipping or self.engine.latest is None or self.engine.stop_event.is_set() or self.held): raise ValueError('Wait for stable live measurement or select a captured trace')
            source=self.calibrated(self.engine.coherent_snapshot()) if self.engine else self.live
            if source is None: raise ValueError('Measurement interrupted; wait for continuous input')
            t=source.clone('Live',source.color); t.role=self.role.currentText(); t.synthetic=bool(getattr(self,'demo',False)); return [t]
        return [self.chosen()]

    def show_analysis(self,ts,result):
        self.clear_analysis()
        palette={'phase_aligned':(70,190,90,55),'phase_attention':(235,175,40,65),'phase_cancellation_risk':(245,60,55,75),'peak_review':(235,175,40,50),'dip_no_boost':(175,90,210,55),'low_coherence':(145,145,145,60)}
        def mark(plot,r):
            lo,hi=r['hz']
            if lo>=hi or lo<=0: return
            region=pg.LinearRegionItem(values=(np.log10(lo),np.log10(hi)),movable=False,brush=pg.mkBrush(*palette[r['kind']]),pen=pg.mkPen(None))
            region.setZValue(-5); self.plots[plot].addItem(region,ignoreBounds=True); self.analysis_regions.append((plot,region))
        focus=next((p for p in result['pairs'] if 'focus_hz' in p),None)
        if focus:
            pair_traces=next(( (a,b) for i,a in enumerate(ts) for b in ts[i+1:] if a.name==focus['a'] and b.name==focus['b']),None)
            if pair_traces:
                self.phase_reference=pair_traces[0].delay_samples/pair_traces[0].fs
                self.focus_names=pair_traces
            for r in focus['regions']: mark('phase',r)
        for r in result['traces'][0]['regions']:
            mark('mag',r)
            if r['kind']=='low_coherence': mark('coh',r)
        self.filters=result['traces'][0]['filters']; self.preview=(ts[0],self.filters) if self.filters else None
        self.redraw()
        header=f"Phase focus: {focus['a']} / {focus['b']} (common reference, other traces temporarily hidden). EQ preview: first selected trace.\n" if focus else 'Highlights / EQ preview: first trace only.\n'
        self.report.setPlainText(header+json.dumps(result,indent=2,ensure_ascii=False))
        self.notify('EQ_PREVIEW')

    def review_live(self):
        try:
            t=self.live.clone('Live',self.live.color); t.role=self.role.currentText(); t.synthetic=bool(getattr(self,'demo',False))
            result=advisor.system_report([t],self.lo.value(),self.hi.value(),self.target.value(),self.environment.currentText())
            self.show_analysis([t],result)
        except Exception as e: self.report.setPlainText(str(e))

    def system_analysis(self):
        try:
            ts=self.selected_system()
            result=advisor.system_report(ts,self.lo.value(),self.hi.value(),self.target.value(),self.environment.currentText(),self.confirm_pair.isChecked())
            self.show_analysis(ts,result)
        except Exception as e: self.err(e)
    def auto_eq(self):
        try:
            traces = self.selected_system()
            if len(traces)>1:
                if not self.multi_position_eq.isChecked():raise AppError('INVALID_INPUT','Enable multi-position EQ first')
                if not self.confirm('MULTI_POSITION_CONFIRM'):return
                if len(self.traces)>=200:return self.notify('CAPTURE_LIMIT',modal=True)
                averaged=average_positions(traces,self.language_ui.tr_text('Position average')+f' ({len(traces)})')
                self.add_trace(averaged);self.list.clearSelection();self.list.setCurrentRow(len(self.traces)-1)
                traces=[averaged]
            trace = traces[0]
            result = advisor.trace_report(trace, self.lo.value(), self.hi.value(),
                                          self.target.value(), self.environment.currentText())
            self.show_analysis([trace], {'traces': [result], 'pairs': []})
            lines = [trace.name, result['status']]
            lines.extend(f"{p['frequency']:g} Hz   {p['gain']:+g} dB   Q {p['q']:g}"
                         for p in result['filters'])
            self.report.setPlainText('\n'.join(lines))
            if result['status'].startswith('remeasure'): self.notify('EQ_UNTRUSTED')
        except Exception as e: self.err(e)

    def align(self):
        try:
            traces = self.selected_system()
            if len(traces) != 2:
                raise ValueError('Ctrl-select two captures and confirm the shared measurement setup in System.')
            result = advisor.system_report(traces, self.lo.value(), self.hi.value(), self.target.value(),
                                           self.environment.currentText(), self.confirm_pair.isChecked())
            self.show_analysis(traces, result)
            self.preview = None
            self.filters = []
            self.redraw()
            pair = result['pairs'][0]
            lines = [f"{pair['a']} / {pair['b']}", pair['status']]
            if 'focus_hz' in pair:
                lo, hi = pair['focus_hz']
                lines.extend([f"Crossover: {lo:g}–{hi:g} Hz",
                              f"Add delay: A {pair['delay_a_ms']:g} ms / B {pair['delay_b_ms']:g} ms",
                              'B polarity: invert' if pair['invert_b'] else 'B polarity: normal',
                              'Verify by measuring the combined response.'])
            self.report.setPlainText('\n'.join(lines))
        except Exception as e: self.err(e)
    def job(self,fn,callback):
        if self.busy:return self.err('Another background operation is running','JOB_BUSY')
        self.busy=True; self.sync_audio_buttons()
        def worker():
            try:self.jobs.put((callback,True,fn()))
            except Exception as e:self.jobs.put((callback,False,AppError(getattr(e,'code','OPERATION_FAILED'),self.notices.redactor.scrub(e))))
        threading.Thread(target=worker,daemon=True).start()
    def ai_analysis(self):
        try:
            if self.busy: return self.err('Another background operation is running')
            ts=self.selected_system(); key=self.key.text(); model=self.model.text()
            self.notices.redactor.register(key)
            lo,hi,target=self.lo.value(),self.hi.value(),self.target.value()
            result=advisor.system_report(ts,lo,hi,target,self.environment.currentText(),self.confirm_pair.isChecked())
            self.show_analysis(ts,result)
            if not key.strip(): return self.err('API key is required','API_KEY_REQUIRED')
            if not self.confirm('API_CONSENT'):return
            points=[advisor.api_points(t,lo,hi) for t in ts]
            self.report.appendPlainText(self.language_ui.tr_text('Analyzing with AI…'))
            language=self.ui_language()
            self.job(lambda:ai.analyze_system(result,points,key,model,language=language),lambda answer:self.report.appendPlainText('\nAI\n'+self.notices.redactor.scrub(answer)))
        except Exception as e:self.err(e)
    def driver_dialog(self):
        if self.audio_state!='idle' or self.audio_fault or self.shutdown_pending is not None or time.monotonic()<self.restart_after: return self.err('Wait for audio shutdown or restart the app before driver operations')
        if self.busy:return self.err('Another background operation is running')
        box=Q.QMessageBox(self); box.setWindowTitle('Driver Manager'); box.setText('Detect Windows audio hardware / installed ASIO drivers. Scan and download applicable audio drivers from Windows Update; no automatic installation.'); inv=box.addButton('Inventory',Q.QMessageBox.ButtonRole.ActionRole); scan=box.addButton('Scan updates',Q.QMessageBox.ButtonRole.ActionRole); settings=box.addButton('Windows Update',Q.QMessageBox.ButtonRole.ActionRole); box.addButton(Q.QMessageBox.StandardButton.Cancel); box.exec()
        if box.clickedButton()==inv:self.job(lambda:drivers.windows_driver('inventory'),lambda r:self.report.setPlainText(json.dumps(r,ensure_ascii=False,indent=2)))
        elif box.clickedButton()==scan:self.job(lambda:drivers.windows_driver('scan'),self.driver_results)
        elif box.clickedButton()==settings:
            try:drivers.open_windows_update()
            except Exception as e:self.err(e)
    def driver_results(self,rows):
        if not rows:return self.report.setPlainText('No matching MEDIA driver update found. Vendor ASIO drivers may require official installer.')
        labels=[f"{i+1}. {r['title']} | {r['hardware_id']}" for i,r in enumerate(rows)]; self.report.setPlainText('\n'.join(labels)); choice,ok=Q.QInputDialog.getItem(self,'Windows Update','Choose matching driver to download (not install)',labels,0,False)
        if ok:
            r=rows[labels.index(choice)]; self.job(lambda:drivers.windows_driver('download',r),lambda v:self.report.setPlainText(json.dumps(v,indent=2)+'\nDownload cache only. Install using Windows Update when appropriate.'))
    def closeEvent(self,event):
        if getattr(self,'closing',False): event.accept(); return
        if self.audio_state in ('starting','stopping') or self.shutdown_pending is not None:
            event.ignore(); return
        active=self.engine is not None
        if not self._close_after_stop and (active or self.dirty):
            code='EXIT_ACTIVE_UNSAVED' if active and self.dirty else 'EXIT_ACTIVE' if active else 'EXIT_UNSAVED'
            if not self.confirm(code): event.ignore(); return
        if active and not self.demo:
            self._close_after_stop=True
            self.stop()
            event.ignore()
            return
        self.closing=True; self.timer.stop(); self.render_timer.stop(); self.stop(); self.settings.hide()
        if self.spectro is not None:self.spectro.hide()
        if self.cross_wizard is not None:self.cross_wizard.hide()
        event.accept()

STYLE = """
QWidget { background:#202426; color:#e1e1e1; font-family:'Segoe UI'; font-size:12px; }
QFrame#panel { background:#1c2022; border:1px solid #464646; }
QFrame#plotPanel { background:#000; border:1px solid #444; }
QLabel { background:transparent; }
QLabel#plotTitle { background:#000; color:#eee; font-weight:bold; padding:3px 8px; font-size:12px; }
QComboBox#plotSmoothing { background:#090909; border:1px solid #62686b; padding:1px 4px; }
QLabel#heading { background:#272d30; color:#ddd; padding:4px 6px; font-size:11px; font-weight:bold; }
QLabel#muted { color:#aaa; font-size:11px; }
QLabel#level { color:#a5e5a5; font-family:Consolas; font-size:11px; }
QLabel#cursor { background:#101010; border:1px solid #444; color:#a5ef99; font-family:Consolas; font-size:15px; padding:5px; }
QPushButton { background:#454c50; border:1px solid #5b5b5b; border-radius:2px; padding:4px 7px; min-height:16px; }
QPushButton:hover { background:#484848; }
QPushButton:checked, QPushButton:pressed { background:#384c38; border-color:#8aa684; color:#d1f2c8; }
QPushButton:disabled { background:#292929; color:#777; border-color:#393939; }
QPushButton#run:enabled, QPushButton#accent { background:#345333; border-color:#73946b; color:#d1f2c8; }
QPushButton#stop:enabled { background:#613737; border-color:#a06060; color:#ffd5d5; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget, QPlainTextEdit { background:#101010; border:1px solid #515151; padding:3px; selection-background-color:#3b5139; }
QListWidget::item { padding:4px; }
QListWidget::item:selected { background:#394a36; }
QTabWidget::pane { border:1px solid #515151; }
QTabBar::tab { background:#303030; border:1px solid #515151; padding:5px 7px; }
QTabBar::tab:selected { background:#161616; color:#b9e8b2; border-bottom:2px solid #83ac79; }
QProgressBar { background:#080808; border:1px solid #444; border-radius:1px; }
QProgressBar::chunk { background:#6dbb51; }
QSplitter::handle { background:#353535; }
QSplitter::handle:hover { background:#696969; }
QToolTip { background:#242424; color:#eee; border:1px solid #777; }
QFrame#controlStrip { background:#1c2022; border:1px solid #586168; }
QFrame#stripGroup { background:#1c2022; border:1px solid #657078; border-radius:5px; }
QFrame#stripMeter { background:#090b0c; border:1px solid #657078; border-radius:5px; }
QFrame#engineCard { background:#444c4f; border:1px solid #47a33c; border-radius:3px; }
QLabel#stripTitle { color:#f2f2f2; border-bottom:1px solid #485156; padding:4px; font-size:12px; }
QLabel#rmsValue { color:#fff; font-size:26px; font-weight:bold; }
QLabel#miniLevel { font-size:10px; color:#c9d0d1; }
QLabel#engineLed { font-size:18px; color:#666; }
QFrame#controlStrip QPushButton { background:#626b70; border:1px solid #424b50; padding:2px 4px; min-height:17px; font-size:11px; }
QFrame#controlStrip QPushButton:checked { background:#889397; color:#fff; border-color:#a2adb1; }
QFrame#controlStrip QPushButton:disabled { background:#343b3e; color:#858c8f; }
QFrame#controlStrip QPushButton#noiseToggle:checked { background:#d92636; border-color:#f04b57; color:#fff; }
QFrame#controlStrip QComboBox, QFrame#controlStrip QSpinBox, QFrame#controlStrip QDoubleSpinBox { background:#c0c7c9; color:#151819; padding:1px 3px; font-size:11px; border:1px solid #727b80; }
QFrame#controlStrip QComboBox:disabled, QFrame#controlStrip QSpinBox:disabled, QFrame#controlStrip QDoubleSpinBox:disabled { background:#454c50; color:#b0b6b9; }
QFrame#controlStrip QProgressBar { background:#090b0c; border:1px solid #727b80; }
QFrame#controlStrip QProgressBar::chunk { background:#40ba35; }
"""

def main():
    """Launch the application using the command-line flags in sys.argv."""
    app=Q.QApplication(sys.argv); app.setStyle('Fusion'); app.setStyleSheet(MODERN_STYLE)
    app.setApplicationName('Smart AutoPhase EQ')
    app.setApplicationVersion(VERSION)
    smoke='--smoke-test' in sys.argv
    settings=C.QSettings('SmartAutoPhaseEQ','Preferences')
    language='en' if settings.value('language','vi')=='en' else 'vi'
    with ExitStack() as cleanup:
        if smoke:
            log_dir=Path(cleanup.enter_context(TemporaryDirectory(prefix='smart-autophase-smoke-')))
        else:
            log_dir=Path(C.QStandardPaths.writableLocation(C.QStandardPaths.StandardLocation.AppLocalDataLocation))
        log_dir.mkdir(parents=True,exist_ok=True)
        lock=C.QLockFile(str(log_dir/'instance.lock')); lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            message,action=message_text('INSTANCE_RUNNING',language)
            if not smoke:
                Q.QMessageBox.warning(None,'Smart AutoPhase EQ',f'{message}\n{action}')
            return 2
        cleanup.callback(lock.unlock)
        fault_path=log_dir/'fault.log'
        if fault_path.exists() and fault_path.stat().st_size>=1048576:
            fault_path.replace(fault_path.with_suffix('.log.1'))
        handler=RotatingFileHandler(log_dir/'audio.log',maxBytes=1048576,backupCount=2,encoding='utf-8')
        cleanup.callback(handler.close)
        logging.basicConfig(level=logging.INFO,handlers=[handler],format='%(asctime)s %(levelname)s %(message)s')
        cleanup.callback(logging.getLogger().removeHandler,handler)
        crash_log=cleanup.enter_context(fault_path.open('a',encoding='utf-8'))
        faulthandler.enable(crash_log)
        cleanup.callback(faulthandler.disable)
        bootstrap_notices=NotificationCenter()
        bootstrap_notices.protect_logs()
        cleanup.callback(install_exception_hooks(bootstrap_notices,fault_path))
        logging.info('Smart AutoPhase EQ %s | Safe Audio=%s', VERSION, safe_audio_requested())
        try:
            w=Window()
        except Exception:
            sys.excepthook(*sys.exc_info())
            if not smoke:
                Q.QMessageBox.warning(None,'Smart AutoPhase EQ',bootstrap_notices.history[-1].text(language,include_detail=False))
            return 1
        w.notices.protect_logs()
        cleanup.callback(install_exception_hooks(w.notices,fault_path))
        w.show()
        if smoke:
            w.start(True)
            def verify():
                engine=w.engine
                ok=(engine is not None and engine.frames>=4 and w.live is not None
                    and engine.noise_gain==0 and not engine.stop_event.is_set())
                w.stop()
                w.close()
                app.exit(0 if ok else 1)
            C.QTimer.singleShot(7000,verify)
        return app.exec()
