import sys, os, threading, queue, json, csv, time, logging, faulthandler
from pathlib import Path
import numpy as np
from scipy.ndimage import uniform_filter1d
from PySide6 import QtWidgets as Q, QtCore as C
import pyqtgraph as pg
from audio import AudioEngine, sd
from dsp import propose_eq, eq_curve, align_pair
import storage, drivers, ai, advisor
from diagnostics import impulse_preview

COLORS=['#f5c568','#65aaff','#c797fa','#ff8484','#72e1b9','#b6d86f']
class Window(Q.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Smart AutoPhase EQ | v0.5.0')
        self.resize(1500,900); self.setMinimumSize(950,620)
        self.engine=None; self.live=None; self.traces=[]; self.filters=[]; self.preview=None; self.jobs=queue.Queue(); self.busy=False; self.updates=[]; self.last=None
        self.audio_state='idle'; self.restart_after=0.; self.audio_fault=False; self.asio_confirmed=False; self.last_cursor_at=0.; self.last_meter_at=0.; self.last_plot_at=0.; self.last_impulse_at=0.
        root=Q.QWidget(); self.setCentralWidget(root)
        outer=Q.QVBoxLayout(root); outer.setContentsMargins(5,5,5,5); outer.setSpacing(4)
        bar=Q.QHBoxLayout(); bar.setSpacing(4); outer.addLayout(bar)
        menu=self.menuBar()
        file_menu=menu.addMenu('File'); file_menu.addAction('Open session',self.load); file_menu.addAction('Save session',self.save); file_menu.addAction('Export CSV',self.export); file_menu.addSeparator(); file_menu.addAction('Exit',self.close)
        config=menu.addMenu('Config'); config.addAction('Refresh devices',self.refresh); config.addAction('Driver Manager',self.driver_dialog)
        view=menu.addMenu('View'); view.addAction('Transfer Function',lambda:self.set_view('tf')); view.addAction('Spectrum',lambda:self.set_view('rta')); view.addAction('All plots',lambda:self.set_view('all')); view.addAction('Reset zoom',self.reset_zoom)
        brand=self.heading('SMART AUTOPHASE EQ'); bar.addWidget(brand); bar.addSpacing(10)
        self.views=Q.QButtonGroup(self); self.view_buttons={}
        for mode,label in [('tf','Transfer Function'),('rta','Spectrum'),('all','All plots')]:
            b=self.button(bar,label,lambda checked=False,m=mode:self.set_view(m))
            b.setCheckable(True); self.views.addButton(b); self.view_buttons[mode]=b
        bar.addStretch()
        self.run_btn=self.button(bar,'Run',lambda:self.start(False)); self.run_btn.setObjectName('run')
        self.demo_btn=self.button(bar,'Demo',lambda:self.start(True))
        self.stop_btn=self.button(bar,'Stop',self.stop); self.stop_btn.setObjectName('stop'); self.stop_btn.setEnabled(False)

        split=Q.QSplitter(C.Qt.Orientation.Horizontal); split.setChildrenCollapsible(False); outer.addWidget(split,1)
        left=Q.QFrame(); left.setObjectName('panel'); left.setMinimumWidth(145)
        l=Q.QVBoxLayout(left); l.setContentsMargins(6,6,6,6); l.setSpacing(4)
        l.addWidget(self.heading('TRANSFER FUNCTION'))
        l.addWidget(Q.QLabel('Session Data'))
        self.list=Q.QListWidget(); self.list.setSelectionMode(Q.QAbstractItemView.SelectionMode.ExtendedSelection); self.list.itemChanged.connect(self.redraw); l.addWidget(self.list,1)
        hint=Q.QLabel('Check: show trace / Ctrl: multi-select'); hint.setWordWrap(True); hint.setObjectName('muted'); l.addWidget(hint)
        self.role=Q.QComboBox(); self.role.addItems(advisor.ROLES); l.addWidget(self.role)
        self.button(l,'Set role on selected',self.assign_role)
        self.button(l,'Capture',self.capture).setObjectName('accent')
        b=Q.QHBoxLayout(); l.addLayout(b); self.button(b,'Rename',self.rename); self.button(b,'Delete',self.delete)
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
        self.plot_coherence.setValue(60)
        acquisition.addWidget(self.plot_coherence)
        self.show_low_coherence = Q.QCheckBox('Faint low coherence')
        self.show_low_coherence.setChecked(True)
        self.show_low_coherence.setToolTip('Show low-confidence magnitude as a dim line. EQ analysis still uses its own coherence rules.')
        acquisition.addWidget(self.show_low_coherence)
        acquisition.addStretch()
        self.cursor=Q.QLabel('CURSOR     — Hz      — dB      — °'); self.cursor.setObjectName('cursor'); p.addWidget(self.cursor)
        self.graph_split=Q.QSplitter(C.Qt.Orientation.Vertical); self.graph_split.setChildrenCollapsible(False); p.addWidget(self.graph_split,1)
        self.plots={}; self.curves={}; self.panes={}; self.analysis_regions=[]; self.phase_reference=None; self.focus_names=None
        self.smoothing = {}
        frequencies=[20,31.5,63,125,250,500,1000,2000,4000,8000,16000,20000]
        ticks=[(float(np.log10(f)),f'{f/1000:g}k' if f>=1000 else f'{f:g}') for f in frequencies]
        for k,title,unit,yrange in [('phase','PHASE','°',(-180,180)),('mag','MAGNITUDE','dB',(-30,20)),('coh','COHERENCE','%',(0,100)),('rta','SPECTRUM / RTA','dBFS',(-120,0))]:
            pane=Q.QFrame(); pane.setObjectName('plotPanel')
            v=Q.QVBoxLayout(pane); v.setContentsMargins(1,1,1,1); v.setSpacing(0)
            header = Q.QHBoxLayout()
            v.addLayout(header)
            header.addWidget(self.heading(title), 1)
            if k in ('phase', 'mag', 'coh'):
                smoothing = Q.QComboBox()
                smoothing.setAccessibleName(f'{title} smoothing')
                for label, bands in [('Off', 0), ('1/24 octave', 24), ('1/12 octave', 12),
                                     ('1/6 octave', 6), ('1/3 octave', 3), ('1/2 octave', 2)]:
                    smoothing.addItem(label, bands)
                smoothing.setCurrentIndex({'phase': 3, 'mag': 4, 'coh': 2}[k])
                header.addWidget(Q.QLabel('Smoothing'))
                header.addWidget(smoothing)
                self.smoothing[k] = smoothing
            g=pg.PlotWidget(); g.setBackground('#000000'); g.setLogMode(x=True,y=False)
            g.setLabel('left',unit); g.showGrid(x=True,y=True,alpha=.24)
            g.setXRange(np.log10(20),np.log10(20000),padding=0); g.setYRange(*yrange,padding=0)
            axis=g.getAxis('bottom'); axis.enableAutoSIPrefix(False); axis.setTicks([ticks])
            for axis_name in ('left','bottom'):
                ax=g.getAxis(axis_name); ax.setPen(pg.mkPen('#666666')); ax.setTextPen(pg.mkPen('#c7c7c7'))
            g.getAxis('left').setWidth(54); g.getPlotItem().hideButtons()
            g.setLabel('bottom','Frequency (Hz)'); g.getAxis('bottom').enableAutoSIPrefix(False)
            g.scene().sigMouseMoved.connect(lambda pos,key=k:self.read_cursor(key,pos))
            v.addWidget(g,1); self.graph_split.addWidget(pane); self.plots[k]=g; self.panes[k]=pane
        self.plots['phase'].setXLink(self.plots['mag']); self.plots['coh'].setXLink(self.plots['mag'])
        impulse_pane=Q.QFrame(); impulse_pane.setObjectName('plotPanel')
        il=Q.QVBoxLayout(impulse_pane); il.setContentsMargins(1,1,1,1); il.setSpacing(0); il.addWidget(self.heading('IMPULSE / BAND-LIMITED TF'))
        self.impulse=pg.PlotWidget(); self.impulse.setBackground('#000000'); self.impulse.setLabel('bottom','Time (ms)'); self.impulse.setLabel('left','Relative (%)'); self.impulse.getAxis('left').setWidth(54); self.impulse.showGrid(x=True,y=True,alpha=.24); self.impulse.setXRange(-45,45,padding=0); self.impulse.setYRange(-100,100,padding=0); self.impulse.getPlotItem().hideButtons(); il.addWidget(self.impulse,1)
        self.impulse_curve=self.impulse.plot(pen=pg.mkPen('#77cb6b',width=1),connect='finite'); self.impulse_note=Q.QLabel('No valid transfer function'); il.addWidget(self.impulse_note)
        self.graph_split.insertWidget(0,impulse_pane); self.impulse_pane=impulse_pane
        mag=self.plots['mag'].getPlotItem(); mag.showAxis('right'); mag.getAxis('right').setLabel('Coherence (%)'); mag.getAxis('right').setWidth(54)
        self.coh_view=pg.ViewBox(enableMenu=False,enableMouse=False); mag.scene().addItem(self.coh_view); mag.getAxis('right').linkToView(self.coh_view); self.coh_view.setXLink(mag.vb); self.coh_view.setYRange(0,100,padding=0); self.coh_view.disableAutoRange(); self.coh_overlay=pg.PlotDataItem(pen=pg.mkPen('#f04444',width=1.5),connect='finite'); self.coh_view.addItem(self.coh_overlay)
        def sync_overlay():
            self.coh_view.setGeometry(mag.vb.sceneBoundingRect()); self.coh_view.linkedViewChanged(mag.vb,self.coh_view.XAxis)
        mag.vb.sigResized.connect(sync_overlay); sync_overlay()
        for k in ('phase','coh','rta'):
            self.plots[k].showAxis('right'); self.plots[k].getAxis('right').setWidth(54); self.plots[k].getAxis('right').setStyle(showValues=False)
        split.addWidget(center)

        right=Q.QFrame(); right.setObjectName('panel'); right.setMinimumWidth(255)
        s=Q.QVBoxLayout(right); s.setContentsMargins(6,6,6,6); s.setSpacing(5)
        s.addWidget(self.heading('CONTROL BAR / LIVE'))
        self.meters=[]; self.levels=[]
        for name in ('REF','MIC'):
            b=Q.QHBoxLayout(); s.addLayout(b); b.addWidget(Q.QLabel(name))
            meter=Q.QProgressBar(); meter.setRange(0,600); meter.setTextVisible(False); meter.setFixedHeight(9); b.addWidget(meter,1); self.meters.append(meter)
            label=Q.QLabel('— dBFS'); label.setObjectName('level'); label.setMinimumWidth(65); b.addWidget(label); self.levels.append(label)
        tabs=Q.QTabWidget(); s.addWidget(tabs,2)
        measure=Q.QWidget(); tabs.addTab(measure,'Measure')
        m=Q.QVBoxLayout(measure); m.setContentsMargins(6,6,6,6); m.setSpacing(4)
        m.addWidget(self.heading('INPUT DEVICE'))
        self.device=Q.QComboBox(); self.device.setMinimumContentsLength(12); self.device.setSizeAdjustPolicy(Q.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon); m.addWidget(self.device)
        self.refresh_btn=self.button(m,'Refresh devices',self.refresh)
        if '--safe-audio' in sys.argv:
            safe=Q.QLabel('Safe audio mode · ASIO disabled'); safe.setWordWrap(True); m.addWidget(safe)
        self.ref=Q.QSpinBox(); self.mic=Q.QSpinBox(); self.ref.setMinimum(1); self.mic.setMinimum(1); self.mic.setValue(2)
        form=Q.QFormLayout(); m.addLayout(form)
        for label,w in [('Reference',self.ref),('Measurement',self.mic)]: form.addRow(label,w)
        self.controls=[self.device,self.ref,self.mic,self.fs,self.n]
        self.noise_arm = Q.QCheckBox('Enable ASIO pink noise')
        m.addWidget(self.noise_arm)
        self.noise_pair = Q.QCheckBox('Also send to paired output (REF loopback)')
        m.addWidget(self.noise_pair)
        self.noise_output = Q.QSpinBox()
        self.noise_output.setMinimum(1)
        form.addRow('Noise output', self.noise_output)
        self.noise_level = Q.QSpinBox()
        self.noise_level.setRange(-65, -20)
        self.noise_level.setValue(-40)
        self.noise_level.setSuffix(' dBFS peak')
        form.addRow('Noise level', self.noise_level)
        self.noise_play = self.button(m, 'Pink Noise', self.set_noise)
        self.noise_play.setCheckable(True)
        self.noise_play.setEnabled(False)
        self.noise_level.valueChanged.connect(lambda _: self.set_noise(self.noise_play.isChecked()))
        self.controls.extend((self.noise_arm, self.noise_output, self.noise_pair))
        m.addWidget(self.heading('MEASUREMENT DELAY'))
        self.delay=Q.QDoubleSpinBox(); self.delay.setRange(-500,500); self.delay.setDecimals(3); self.delay.setSuffix(' ms'); m.addWidget(self.delay)
        b=Q.QHBoxLayout(); m.addLayout(b); self.button(b,'Find Delay',self.find); self.button(b,'Set delay',self.set_delay)
        self.button(m,'Driver Manager',self.driver_dialog); m.addStretch()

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
        self.button(e,'Auto EQ / Preview',self.auto_eq).setObjectName('accent'); self.button(e,'Align 2 traces',self.align); self.button(e,'Clear EQ',self.clear_eq); e.addStretch()
        system=Q.QWidget(); tabs.addTab(system,'System')
        sy=Q.QVBoxLayout(system); sy.setContentsMargins(6,6,6,6); sy.setSpacing(4)
        sy.addWidget(self.heading('SYSTEM ANALYSIS'))
        self.environment=Q.QComboBox(); self.environment.addItems(list(advisor.PROFILES)); sy.addWidget(self.environment)
        self.confirm_pair=Q.QCheckBox('Same mic / reference / gain / clock'); sy.addWidget(self.confirm_pair)
        self.auto_review=Q.QCheckBox('Analyze after capture / stop'); self.auto_review.setChecked(True); sy.addWidget(self.auto_review)
        self.button(sy,'Analyze selected (1–8)',self.system_analysis).setObjectName('accent')
        self.button(sy,'Clear highlights',self.clear_analysis)
        legend=Q.QLabel('Phase: green aligned, amber attention, red cancellation risk. Mag: amber peak, purple dip, gray low coherence.'); legend.setWordWrap(True); sy.addWidget(legend)
        sy.addWidget(self.heading('SYNTHETIC TEST DATA'))
        self.scenario=Q.QComboBox(); self.scenario.addItems(list(advisor.SCENARIOS)); sy.addWidget(self.scenario)
        self.button(sy,'Load synthetic case',self.load_case); sy.addStretch()
        ai_tab=Q.QWidget(); tabs.addTab(ai_tab,'AI')
        a=Q.QVBoxLayout(ai_tab); a.setContentsMargins(6,6,6,6); a.addWidget(self.heading('AI ANALYSIS'))
        self.key=Q.QLineEdit(); self.key.setEchoMode(Q.QLineEdit.EchoMode.Password); self.key.setPlaceholderText('OpenAI API key (session only)'); a.addWidget(self.key)
        self.model=Q.QLineEdit('gpt-4.1-mini'); a.addWidget(Q.QLabel('Model')); a.addWidget(self.model); self.button(a,'Analyze selected system',self.ai_analysis); a.addStretch()
        s.addWidget(self.heading('RESULT / LOG')); self.report=Q.QPlainTextEdit(); self.report.setReadOnly(True); self.report.setMinimumHeight(70); s.addWidget(self.report,1)
        split.addWidget(right); split.setStretchFactor(0,0); split.setStretchFactor(1,1); split.setStretchFactor(2,0); split.setSizes([165,1080,255])

        footer=Q.QHBoxLayout(); outer.addLayout(footer)
        self.status=Q.QLabel('Stopped'); self.status.setObjectName('muted'); outer.addWidget(self.status)
        self.button(footer,'Capture',self.capture); self.button(footer,'Reset Avg',self.reset_average); self.button(footer,'Spectrum View',lambda:self.set_view('rta')); self.button(footer,'TF View',lambda:self.set_view('tf')); self.button(footer,'Reset zoom',self.reset_zoom)
        for label,panel in [('Data bar',left),('Control bar',right)]:
            b=self.button(footer,label,lambda checked,w=panel:w.setVisible(checked)); b.setCheckable(True); b.setChecked(True)
        self.list.itemSelectionChanged.connect(self.clear_analysis)
        self.environment.currentIndexChanged.connect(self.clear_analysis)
        self.confirm_pair.toggled.connect(self.clear_analysis)
        for control in (self.lo,self.hi,self.target): control.valueChanged.connect(self.clear_analysis)
        self.set_view('tf')
        for smoothing in self.smoothing.values():
            smoothing.currentIndexChanged.connect(self.redraw)
        self.plot_coherence.valueChanged.connect(self.redraw)
        self.show_low_coherence.toggled.connect(self.redraw)
        self.timer = C.QTimer(self)
        self.timer.setTimerType(C.Qt.TimerType.CoarseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(50)
        self.refresh()
        self.redraw()

    def heading(self,text):
        w=Q.QLabel(text); w.setObjectName('heading'); return w

    def set_view(self,mode):
        visible={'tf':('phase','mag'),'rta':('rta',),'all':('phase','mag','coh','rta')}[mode]
        self.visible_plots = visible
        for k,pane in self.panes.items(): pane.setVisible(k in visible)
        self.view_buttons[mode].setChecked(True)
        self.impulse_pane.setVisible(mode!='rta')
        self.graph_split.setSizes({'tf':[140,330,350,0,0],'rta':[0,0,0,0,800],'all':[120,220,240,90,180]}[mode])
        self.redraw()

    def reset_zoom(self):
        for k,yrange in [('phase',(-180,180)),('mag',(-30,20)),('coh',(0,100)),('rta',(-120,0))]:
            g=self.plots[k]; g.setXRange(np.log10(20),np.log10(20000),padding=0); g.setYRange(*yrange,padding=0)

    def read_cursor(self,k,pos):
        now=time.monotonic()
        if now-self.last_cursor_at<.05: return
        self.last_cursor_at=now
        g=self.plots[k]; vb=g.getViewBox()
        if not vb.sceneBoundingRect().contains(pos): return
        x=vb.mapSceneToView(pos).x()
        if not np.isfinite(x) or not 0<=x<=5: return
        hz=10**x
        if not 20<=hz<=20000: return
        t=self.focus_names[0] if self.focus_names else self.live
        i=self.list.currentRow()
        if t is None and 0<=i<len(self.traces): t=self.traces[i]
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
            if not len(f) or not f[0] <= hz <= f[-1]:
                return None
            index = min(np.searchsorted(f, hz), len(f) - 1)
            if index and hz - f[index - 1] < f[index] - hz:
                index -= 1
            return f'{y[index]:+.{precision}f} {suffix}' if np.isfinite(y[index]) else None

        mag = plot_value('mag', 'dB', 2)
        if mag is None:
            faint_mag = plot_value('mag', 'dB', 2, dim=True)
            mag = f'{faint_mag} (low coherence)' if faint_mag else '— dB'
        phase = plot_value('phase', '°', 1) or '— °'
        self.cursor.setText(f'CURSOR    {hz:,.1f} Hz    {t.rta[j]:.1f} dBFS' if k=='rta' else f'CURSOR    {hz:,.1f} Hz    {mag}    {phase}    {t.coh[j]*100:.0f} %')

    def update_meters(self,levels=None):
        for i,meter in enumerate(self.meters):
            value=float(levels[i]) if levels is not None else float('-inf')
            finite=np.isfinite(value)
            meter.setValue(int(np.clip((value+60)*10,0,600)) if finite else 0)
            self.levels[i].setText(f'{value:.1f} dBFS' if finite else '— dBFS')

    def button(self,layout,label,fn):
        b=Q.QPushButton(label); b.clicked.connect(fn); layout.addWidget(b); return b
    def err(self,e): Q.QMessageBox.warning(self,'Smart AutoPhase EQ',str(e))
    def refresh(self):
        if self.audio_state!='idle' or self.audio_fault or time.monotonic()<self.restart_after: return
        self.device.clear()
        try:
            # Never terminate/reinitialize PortAudio during app use; restart app after hotplug if necessary.
            hosts=sd.query_hostapis(); devs=sd.query_devices(); rows=[]
            for i,d in enumerate(devs):
                if d['max_input_channels']>=2:
                    host=hosts[d['hostapi']]['name']
                    if '--safe-audio' in sys.argv and 'ASIO' in host.upper(): continue
                    rows.append((0 if 'WASAPI' in host.upper() else 2 if 'ASIO' in host.upper() else 1,i,d,host))
            for _,i,d,h in sorted(rows,key=lambda a:(a[0],a[1])): self.device.addItem(f"{h} | {d['name']} ({d['max_input_channels']} in)",(i,int(d['max_input_channels']),int(d['max_output_channels']),h))
            if not getattr(self,'connected',False):
                self.device.currentIndexChanged.connect(self.channels); self.connected=True
            self.channels()
        except Exception as e: self.status.setText(f'Device scan: {e}')
    def channels(self,*_):
        d=self.device.currentData(); mx=d[1] if d else 2; self.ref.setMaximum(mx); self.mic.setMaximum(mx)
        outputs = 0
        if d and len(d)>3 and 'ASIO' in d[3].upper():
            outputs = d[2]
        self.noise_output.setMaximum(max(1, outputs))
        self.noise_output.setEnabled(outputs > 0)
        self.noise_arm.setEnabled(outputs > 0)
        self.noise_pair.setEnabled(outputs > 1)
        if not outputs:
            self.noise_arm.setChecked(False)

    def set_noise(self, playing):
        if self.engine is not None and self.noise_play.isEnabled():
            self.engine.noise_gain = 10 ** (self.noise_level.value() / 20) if playing else 0.

    def sync_audio_buttons(self):
        idle=self.audio_state=='idle' and not self.audio_fault and time.monotonic()>=self.restart_after
        for w in self.controls+[self.refresh_btn,self.run_btn,self.demo_btn]: w.setEnabled(idle)
        if idle: self.channels()
        self.stop_btn.setEnabled(self.audio_state=='running')

    def start(self,demo):
        if self.audio_state!='idle' or self.audio_fault or time.monotonic()<self.restart_after or self.engine is not None: return
        if self.busy:return self.err('Wait for the current background operation to finish')
        self.audio_state='starting'; self.sync_audio_buttons()
        eng=None
        try:
            d=self.device.currentData()
            if not demo and d is None: raise ValueError('No 2-channel audio device')
            if not demo and self.ref.value()==self.mic.value(): raise ValueError('REF and MIC must differ')
            if not demo and 'ASIO' in d[3].upper() and not self.asio_confirmed:
                if Q.QMessageBox.question(self,'ASIO driver stability','ASIO runs native vendor drivers. If Windows has restarted during measurement, use WASAPI or Demo until the driver is checked. Continue with ASIO?')!=Q.QMessageBox.StandardButton.Yes: return
                self.asio_confirmed=True
            self.confirm_pair.setChecked(False)
            noise_output=self.noise_output.value()-1 if not demo and self.noise_arm.isChecked() else None
            eng=AudioEngine(int(self.fs.currentText()),int(self.n.currentText()))
            logging.info('Audio start demo=%s device=%s fs=%s fft=%s noise=%s',demo,self.device.currentText(),self.fs.currentText(),self.n.currentText(),noise_output is not None)
            eng.start(None if demo else d[0],self.ref.value()-1,self.mic.value()-1,demo,noise_output=noise_output,noise_pair=self.noise_pair.isChecked())
            self.engine=eng; self.demo=demo; self.live=None; self.last=None; self.delay.setValue(0); self.audio_state='running'; self.clear_eq()
            self.noise_play.setEnabled(noise_output is not None)
            self.status.setText('DEMO — synthetic signal' if demo else 'LIVE — hardware input')
        except Exception as e:
            logging.exception('Audio start failed')
            if eng is not None:
                try: eng.stop()
                except Exception: self.audio_fault=True; logging.exception('Failed startup cleanup')
            self.engine=None; self.audio_state='idle'; self.restart_after=time.monotonic()+3
            self.err(str(e)+(' — restart application before using audio again' if self.audio_fault else ''))
        finally:
            if self.audio_state=='starting': self.audio_state='idle'
            self.sync_audio_buttons()

    def stop(self):
        if self.audio_state!='running' or self.engine is None: return
        self.audio_state='stopping'; self.sync_audio_buttons()
        eng=self.engine; valid=eng.frames>=4 and not eng.clipping and not eng.stream_error
        self.noise_play.setChecked(False); self.noise_play.setEnabled(False)
        try:
            logging.info('Audio stop')
            eng.stop()
        except Exception as e:
            self.audio_fault=True; valid=False; logging.exception('Audio shutdown failed')
            self.report.setPlainText(str(e)+' — restart application before using audio again')
        finally:
            self.engine=None; self.audio_state='idle'; self.restart_after=time.monotonic()+3
            self.status.setText('Audio fault — restart application' if self.audio_fault else 'Stopped — driver cooldown (3 s)')
            self.update_meters(); self.sync_audio_buttons()
        if not valid:
            self.live=None; self.last=None; self.clear_eq()
        if valid and self.live is not None and self.auto_review.isChecked() and not getattr(self,'closing',False): self.review_live()

    def audio_command(self,kind,value=None):
        if self.audio_state!='running' or not self.engine: return self.err('Start measurement first')
        try: self.engine.commands.put_nowait((kind,value))
        except queue.Full: self.status.setText('Measurement command busy')

    def find(self): self.audio_command('find')
    def set_delay(self):
        if self.engine: self.audio_command('delay',round(self.delay.value()*self.engine.fs/1000))
        else: self.err('Start measurement first')
    def reset_average(self): self.audio_command('reset')
    def tick(self):
        now=time.monotonic()
        if self.audio_state=='idle' and not self.audio_fault and self.restart_after and now>=self.restart_after:
            self.restart_after=0.; self.sync_audio_buttons(); self.status.setText('Ready — stopped')
        if self.audio_state=='running' and self.engine:
            e=self.engine
            try:
                while True:
                    kind,value=e.results.get_nowait()
                    if kind=='error': logging.error('Audio: %s',value); self.report.setPlainText(str(value))
                    else:
                        lag,quality=value; self.delay.setValue(lag*1000/e.fs); self.live=None; self.last=None; self.clear_eq(); self.report.setPlainText(f'Delay: {self.delay.value():.3f} ms'+(f' | correlation {quality:.3f}' if quality is not None else ''))
            except queue.Empty: pass
            if e.stop_event.is_set():
                self.stop()
                if e.stream_error:
                    self.status.setText('Audio stream interrupted')
                    self.report.setPlainText(e.stream_error)
                return
            if now-self.last_meter_at>=.15:
                self.last_meter_at=now
                self.status.setText(f"{'DEMO' if self.demo else 'LIVE'} | REF {e.levels[0]:.1f} dBFS | MIC {e.levels[1]:.1f} dBFS | frames {e.frames} | gaps {e.dropped}"+(' | CLIP!' if e.clipping else ''))
                self.update_meters(e.levels)
            if e.latest is not self.last and now-self.last_plot_at>=.10:
                self.last_plot_at=now; self.last=e.latest; self.live=e.latest; self.redraw(live_only=True)
        try:
            while True:
                callback,ok,result=self.jobs.get_nowait(); self.busy=False
                if ok: callback(result)
                else: self.err(result)
        except queue.Empty: pass
    def set_curve_data(self, curve, kind, frequencies, values, coherence, faint_curve=None):
        bands = self.smoothing[kind].currentData() if kind in self.smoothing else 0
        phase = kind == 'phase'
        gated = kind in ('phase', 'mag')
        threshold = self.plot_coherence.value() / 100
        if bands and len(frequencies) > 1:
            log_f = np.log2(frequencies)
            grid = np.linspace(log_f[0], log_f[-1], 1536)
            size = max(1, 2 * round(.5 / (bands * (grid[1] - grid[0]))) + 1)
            finite = np.isfinite(values)
            weights = np.where(finite, coherence if gated else 1., 0.)
            weight = uniform_filter1d(np.interp(grid, log_f, weights), size=size)
            source = np.exp(1j * np.deg2rad(values)) if phase else values
            sampled = np.interp(grid, log_f, np.where(finite, source, 0) * weights)
            averaged = uniform_filter1d(sampled, size=size) / np.maximum(weight, 1e-9)
            valid = weight >= max(1e-6, threshold if gated else 0.)
            if phase:
                valid &= np.abs(averaged) >= .2
            if faint_curve is not None:
                faint_curve.setData(np.exp2(grid), np.where(weight >= 1e-6, averaged, np.nan))
            values = np.where(valid, np.angle(averaged, deg=True) if phase else averaged, np.nan)
            frequencies = np.exp2(grid)
        elif gated:
            if faint_curve is not None:
                faint_curve.setData(frequencies, values)
            values = np.where(coherence >= threshold, values, np.nan)
        if phase:
            values = values.copy()
            values[1:][np.abs(np.diff(values)) > 180] = np.nan
        curve.setData(frequencies, values)

    def redraw(self,*_,live_only=False):
        entries=[]
        if self.live is not None: entries.append(('live',self.live))
        for i,t in enumerate(() if live_only else self.traces):
            item=self.list.item(i)
            if item is not None and item.checkState()==C.Qt.CheckState.Checked: entries.append((f't{i}',t))
        if self.focus_names is not None: entries=[(ident,t) for ident,t in entries if any(t is focus for focus in self.focus_names)]
        desired={key for key in self.curves if live_only and key[0] != 'live'}
        for id,t in entries:
            for k,g in self.plots.items():
                if k not in self.visible_plots:
                    continue
                key=(id,k); desired.add(key); mask=t.f>0; y=getattr(t,k).copy(); y=y*100 if k=='coh' else y
                if k=='phase':
                    if self.phase_reference is not None: y=(y+360*t.f*(self.phase_reference-t.delay_samples/t.fs)+180)%360-180
                if key not in self.curves:
                    self.curves[key] = g.plot(pen=pg.mkPen(t.color, width=1.5 if id == 'live' else 1), connect='finite')
                elif not live_only:
                    self.curves[key].setPen(pg.mkPen(t.color, width=1.5 if id == 'live' else 1))
                faint_curve = None
                if k == 'mag' and self.show_low_coherence.isChecked():
                    faint_key = (id, k, 'dim')
                    desired.add(faint_key)
                    color = pg.mkColor(t.color)
                    color.setAlpha(100)
                    if faint_key not in self.curves:
                        self.curves[faint_key] = g.plot(pen=pg.mkPen(color, width=1), connect='finite')
                        self.curves[faint_key].setZValue(-1)
                    elif not live_only:
                        self.curves[faint_key].setPen(pg.mkPen(color, width=1))
                    faint_curve = self.curves[faint_key]
                self.set_curve_data(self.curves[key], k, t.f[mask], y[mask], t.coh[mask], faint_curve)
        if self.preview and not live_only:
            t,filters=self.preview; d,ph=eq_curve(t.f,t.fs,filters); mask=t.f>0
            for k,y in [('mag',t.mag+d),('phase',(t.phase+ph+180)%360-180)]:
                if k not in self.visible_plots:
                    continue
                if k=='phase':
                    if self.phase_reference is not None: y=(y+360*t.f*(self.phase_reference-t.delay_samples/t.fs)+180)%360-180
                key=('preview',k); desired.add(key)
                if key not in self.curves: self.curves[key]=self.plots[k].plot(pen=pg.mkPen('#ffffff',width=2,style=C.Qt.PenStyle.DashLine),connect='finite')
                self.set_curve_data(self.curves[key], k, t.f[mask], y[mask], t.coh[mask])
        for key in set(self.curves)-desired: self.plots[key[1]].removeItem(self.curves.pop(key))
        self.update_auxiliary(live_only)

    def update_auxiliary(self,live_only=False):
        t=self.focus_names[0] if self.focus_names else self.live
        row=self.list.currentRow()
        if t is None and 0<=row<len(self.traces): t=self.traces[row]
        if t is None:
            self.coh_overlay.setData([],[]); self.impulse_curve.setData([],[]); self.impulse_note.setText('No valid transfer function'); return
        if 'mag' in self.visible_plots:
            mask=(t.f>=20)&(t.f<=20000)&np.isfinite(t.coh)
            self.coh_overlay.setData(np.log10(t.f[mask]),100*t.coh[mask])
        now=time.monotonic()
        if self.impulse_pane.isHidden() or (live_only and now-self.last_impulse_at<.5): return
        self.last_impulse_at=now
        ms,y=impulse_preview(t)
        self.impulse_curve.setData(ms,y); self.impulse_curve.setPen(pg.mkPen(t.color,width=1))
        self.impulse_note.setText(t.name+' | estimated band-limited TF, relative level' if len(ms) else 'Insufficient coherent data for impulse preview')
    def add_trace(self,t):
        self.traces.append(t); item=Q.QListWidgetItem(f'[{t.role}] {t.name}'); item.setForeground(pg.mkColor(t.color)); item.setFlags(item.flags()|C.Qt.ItemFlag.ItemIsUserCheckable); item.setCheckState(C.Qt.CheckState.Checked); self.list.addItem(item); self.redraw()
    def capture(self):
        if self.live is None or (self.engine and (self.engine.frames<4 or self.engine.clipping)): return self.err('Wait for valid, unclipped measurement (4+ FFT frames)')
        if len(self.traces)>=200:return self.err('200 trace limit')
        name,ok=Q.QInputDialog.getText(self,'Capture','Name',text=f"{'DEMO ' if getattr(self,'demo',False) else ''}{self.role.currentText()} {len(self.traces)+1}")
        if ok and name.strip():
            t=self.live.clone(name.strip(),COLORS[len(self.traces)%len(COLORS)]); t.role=self.role.currentText(); t.synthetic=bool(getattr(self,'demo',False))
            self.add_trace(t); self.list.clearSelection(); self.list.setCurrentRow(len(self.traces)-1)
            if self.auto_review.isChecked(): self.system_analysis()
    def rename(self):
        i=self.list.currentRow()
        if i<0:return
        name,ok=Q.QInputDialog.getText(self,'Rename','Name',text=self.traces[i].name)
        if ok and name.strip(): self.traces[i].name=name.strip(); self.list.item(i).setText(f'[{self.traces[i].role}] {name.strip()}'); self.clear_analysis()
    def delete(self):
        for i in sorted([self.list.row(x) for x in self.list.selectedItems()],reverse=True): self.traces.pop(i); self.list.takeItem(i)
        self.clear_eq(); self.redraw()
    def save(self):
        p,_=Q.QFileDialog.getSaveFileName(self,'Save project','','Smart EQ (*.npz)')
        if p:
            try: storage.save(p if p.endswith('.npz') else p+'.npz',self.traces)
            except Exception as e:self.err(e)
    def load(self):
        p,_=Q.QFileDialog.getOpenFileName(self,'Open project','','Smart EQ (*.npz)')
        if p:
            try:
                ts=storage.load(p); self.confirm_pair.setChecked(False); self.traces=[]; self.list.clear(); self.clear_eq()
                for t in ts:self.add_trace(t)
            except Exception as e:self.err(e)
    def chosen(self):
        i=self.list.currentRow(); t=self.traces[i] if i>=0 else self.live
        if t is None: raise ValueError('Select or capture a measurement first')
        return t
    def export(self):
        try:
            t=self.chosen(); p,_=Q.QFileDialog.getSaveFileName(self,'Export trace','','CSV (*.csv)')
            if p:
                with open(p if p.endswith('.csv') else p+'.csv','w',newline='',encoding='utf-8') as f:
                    w=csv.writer(f); w.writerow(['frequency_hz','magnitude_db','phase_deg','coherence','rta_dbfs','measurement_delay_samples','sample_rate']); w.writerows(zip(t.f,t.mag,t.phase,t.coh,t.rta,[t.delay_samples]*len(t.f),[t.fs]*len(t.f)))
        except Exception as e:self.err(e)
    def clear_eq(self):
        self.filters=[]; self.preview=None; self.clear_analysis(); self.redraw()

    def clear_analysis(self,*_):
        for k,item in self.analysis_regions: self.plots[k].removeItem(item)
        self.analysis_regions=[]; self.phase_reference=None; self.focus_names=None; self.preview=None; self.filters=[]
        if hasattr(self,'cursor'): self.cursor.setText('CURSOR     — Hz      — dB      — °')
        self.redraw()

    def assign_role(self):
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
        rows=sorted(self.list.row(x) for x in self.list.selectedItems())
        if rows: return [self.traces[i] for i in rows]
        if self.live is not None:
            t=self.live.clone('Live',self.live.color); t.role=self.role.currentText(); t.synthetic=bool(getattr(self,'demo',False)); return [t]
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
            if len(traces) != 1:
                raise ValueError('Select one trace for EQ preview.')
            trace = traces[0]
            result = advisor.trace_report(trace, self.lo.value(), self.hi.value(),
                                          self.target.value(), self.environment.currentText())
            self.show_analysis([trace], {'traces': [result], 'pairs': []})
            lines = [trace.name, result['status']]
            lines.extend(f"{p['frequency']:g} Hz   {p['gain']:+g} dB   Q {p['q']:g}"
                         for p in result['filters'])
            self.report.setPlainText('\n'.join(lines))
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
        if self.busy:return self.err('Another background operation is running')
        self.busy=True
        def worker():
            try:self.jobs.put((callback,True,fn()))
            except Exception as e:self.jobs.put((callback,False,str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def ai_analysis(self):
        try:
            if self.busy: return self.err('Another background operation is running')
            ts=self.selected_system(); key=self.key.text(); model=self.model.text()
            lo,hi,target=self.lo.value(),self.hi.value(),self.target.value()
            result=advisor.system_report(ts,lo,hi,target,self.environment.currentText(),self.confirm_pair.isChecked())
            self.show_analysis(ts,result)
            if not key.strip(): return self.err('API key is required')
            if Q.QMessageBox.question(self,'AI API','Send selected measurements, names, roles and environment to OpenAI? API charges may apply.')!=Q.QMessageBox.StandardButton.Yes:return
            points=[advisor.api_points(t,lo,hi) for t in ts]
            self.report.appendPlainText('\nAnalyzing with AI…')
            self.job(lambda:ai.analyze_system(result,points,key,model),lambda answer:self.report.appendPlainText('\nAI REPORT\n'+answer))
        except Exception as e:self.err(e)
    def driver_dialog(self):
        if self.audio_state!='idle' or self.audio_fault or time.monotonic()<self.restart_after: return self.err('Wait for audio shutdown or restart the app before driver operations')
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
        if self.audio_state in ('starting','stopping'): event.ignore(); return
        self.closing=True; self.timer.stop(); self.stop(); event.accept()

STYLE = """
QWidget { background:#202426; color:#e1e1e1; font-family:'Segoe UI'; font-size:12px; }
QFrame#panel { background:#1c2022; border:1px solid #464646; }
QFrame#plotPanel { background:#000; border:1px solid #444; }
QLabel { background:transparent; }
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
"""

if __name__=='__main__':
    app=Q.QApplication(sys.argv); app.setStyle('Fusion'); app.setStyleSheet(STYLE)
    app.setApplicationName('Smart AutoPhase EQ')
    log_dir=Path(C.QStandardPaths.writableLocation(C.QStandardPaths.StandardLocation.AppLocalDataLocation)); log_dir.mkdir(parents=True,exist_ok=True)
    from logging.handlers import RotatingFileHandler
    logging.basicConfig(level=logging.INFO,handlers=[RotatingFileHandler(log_dir/'audio.log',maxBytes=1048576,backupCount=2,encoding='utf-8')],format='%(asctime)s %(levelname)s %(message)s')
    crash_log=open(log_dir/'fault.log','a',encoding='utf-8'); faulthandler.enable(crash_log)
    lock=C.QLockFile(str(log_dir/'instance.lock')); lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        Q.QMessageBox.warning(None,'Smart AutoPhase EQ','Another instance is already running. Close it first.'); sys.exit(2)
    w=Window()
    if '--smoke-test' in sys.argv:
        w.show()
        w.start(True)
        def verify():
            ok=w.engine is not None and w.engine.frames>=4 and w.live is not None
            w.close()
            app.exit(0 if ok else 1)
        C.QTimer.singleShot(7000,verify)
    else:
        w.show()
    sys.exit(app.exec())
