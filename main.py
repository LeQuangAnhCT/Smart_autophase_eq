import sys, os, threading, queue, json, csv
from pathlib import Path
import numpy as np
from PySide6 import QtWidgets as Q, QtCore as C
import pyqtgraph as pg
from audio import AudioEngine, sd
from dsp import propose_eq, eq_curve, align_pair
import storage, drivers, ai

COLORS=['#f5c568','#65aaff','#c797fa','#ff8484','#72e1b9','#b6d86f']
class Window(Q.QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle('Smart AutoPhase EQ  |  v0.1.0'); self.resize(1450,850)
        self.engine=None; self.live=None; self.traces=[]; self.filters=[]; self.preview=None; self.jobs=queue.Queue(); self.busy=False; self.updates=[]; self.last=None
        root=Q.QWidget(); self.setCentralWidget(root); outer=Q.QVBoxLayout(root); bar=Q.QHBoxLayout(); outer.addLayout(bar)
        self.device=Q.QComboBox(); self.device.setMinimumWidth(260); bar.addWidget(self.device,1)
        self.ref=Q.QSpinBox(); self.mic=Q.QSpinBox(); self.ref.setMinimum(1); self.mic.setMinimum(1); self.mic.setValue(2)
        for label,w in [('REF',self.ref),('MIC',self.mic)]: bar.addWidget(Q.QLabel(label)); bar.addWidget(w)
        self.fs=Q.QComboBox(); self.fs.addItems(['48000','44100','96000']); self.n=Q.QComboBox(); self.n.addItems(['32768','65536','16384','8192','4096','131072']); bar.addWidget(self.fs); bar.addWidget(self.n)
        self.controls=[self.device,self.ref,self.mic,self.fs,self.n]
        self.refresh_btn=self.button(bar,'Refresh',self.refresh); self.run_btn=self.button(bar,'Run',lambda:self.start(False)); self.demo_btn=self.button(bar,'Demo',lambda:self.start(True)); self.stop_btn=self.button(bar,'Stop',self.stop); self.stop_btn.setEnabled(False)
        self.button(bar,'Find Delay',self.find); self.button(bar,'Drivers',self.driver_dialog)
        row=Q.QHBoxLayout(); outer.addLayout(row); self.status=Q.QLabel('Stopped'); row.addWidget(self.status,1); self.delay=Q.QDoubleSpinBox(); self.delay.setRange(-500,500); self.delay.setDecimals(3); self.delay.setSuffix(' ms'); row.addWidget(Q.QLabel('Measurement compensation')); row.addWidget(self.delay); self.button(row,'Set delay',self.set_delay)
        split=Q.QSplitter(); outer.addWidget(split,1); plots=Q.QWidget(); p=Q.QVBoxLayout(plots); p.setContentsMargins(0,0,0,0); self.plots={}; self.curves={}
        for k,title,unit,yrange in [('mag','Transfer function / Magnitude','dB',(-30,20)),('phase','Phase','°',(-180,180)),('coh','Coherence','%',(0,100)),('rta','RTA — FFT bin level','dBFS',(-120,0))]:
            g=pg.PlotWidget(title=title); g.setBackground('#101820'); g.setLogMode(x=True,y=False); g.setLabel('left',unit); g.setLabel('bottom','Hz'); g.showGrid(x=True,y=True,alpha=.22); g.setXRange(np.log10(20),np.log10(20000),padding=0); g.setYRange(*yrange,padding=0); p.addWidget(g,1); self.plots[k]=g
            if k!='mag': g.setXLink(self.plots['mag'])
        split.addWidget(plots); side=Q.QWidget(); s=Q.QVBoxLayout(side); split.addWidget(side); split.setSizes([1050,400]); side.setMinimumWidth(310)
        s.addWidget(Q.QLabel('MEASUREMENTS')); self.list=Q.QListWidget(); self.list.setSelectionMode(Q.QAbstractItemView.SelectionMode.ExtendedSelection); self.list.itemChanged.connect(self.redraw); s.addWidget(self.list,1)
        b=Q.QHBoxLayout(); s.addLayout(b); self.button(b,'Capture',self.capture); self.button(b,'Rename',self.rename); self.button(b,'Delete',self.delete)
        b=Q.QHBoxLayout(); s.addLayout(b); self.button(b,'Save',self.save); self.button(b,'Open',self.load); self.button(b,'Export CSV',self.export)
        form=Q.QFormLayout(); s.addLayout(form); self.lo=Q.QDoubleSpinBox(); self.lo.setRange(20,20000); self.lo.setValue(80); self.hi=Q.QDoubleSpinBox(); self.hi.setRange(20,20000); self.hi.setValue(12000); self.target=Q.QDoubleSpinBox(); self.target.setRange(-40,40); self.target.setValue(0)
        for label,w in [('Low Hz',self.lo),('High Hz',self.hi),('Target dB',self.target)]: form.addRow(label,w)
        b=Q.QHBoxLayout(); s.addLayout(b); self.button(b,'Auto EQ',self.auto_eq); self.button(b,'Align 2 traces',self.align); self.button(b,'Clear EQ',self.clear_eq)
        self.report=Q.QPlainTextEdit(); self.report.setReadOnly(True); s.addWidget(self.report,1)
        self.key=Q.QLineEdit(); self.key.setEchoMode(Q.QLineEdit.EchoMode.Password); self.key.setPlaceholderText('OpenAI API key (session only)'); s.addWidget(self.key); self.model=Q.QLineEdit('gpt-4.1-mini'); s.addWidget(self.model); self.button(s,'AI Analyze (send measurement data)',self.ai_analysis)
        self.timer=C.QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(100); self.refresh(); self.redraw()
    def button(self,layout,label,fn):
        b=Q.QPushButton(label); b.clicked.connect(fn); layout.addWidget(b); return b
    def err(self,e): Q.QMessageBox.warning(self,'Smart AutoPhase EQ',str(e))
    def refresh(self):
        if self.engine: return
        self.device.clear()
        try:
            # Reinitialize only when no active audio stream.
            sd._terminate(); sd._initialize()
            hosts=sd.query_hostapis(); devs=sd.query_devices(); rows=[]
            for i,d in enumerate(devs):
                if d['max_input_channels']>=2:
                    host=hosts[d['hostapi']]['name']; rows.append((0 if 'ASIO' in host.upper() else 1 if 'WASAPI' in host.upper() else 2,i,d,host))
            for _,i,d,h in sorted(rows,key=lambda a:(a[0],a[1])): self.device.addItem(f"{h} | {d['name']} ({d['max_input_channels']} in)",(i,int(d['max_input_channels'])))
            if not getattr(self,'connected',False):
                self.device.currentIndexChanged.connect(self.channels); self.connected=True
            self.channels()
        except Exception as e: self.status.setText(f'Device scan: {e}')
    def channels(self,*_):
        d=self.device.currentData(); mx=d[1] if d else 2; self.ref.setMaximum(mx); self.mic.setMaximum(mx)
    def start(self,demo):
        if self.engine:return
        if self.busy:return self.err('Wait for the current background operation to finish')
        try:
            if not demo and self.device.currentData() is None: raise ValueError('No 2-channel audio device. Connect interface and Refresh.')
            if not demo and self.ref.value()==self.mic.value(): raise ValueError('REF and MIC must differ')
            eng=AudioEngine(int(self.fs.currentText()),int(self.n.currentText())); eng.start(None if demo else self.device.currentData()[0],self.ref.value()-1,self.mic.value()-1,demo); self.engine=eng; self.demo=demo; self.live=None; self.last=None; self.delay.setValue(0); self.clear_eq()
            for w in self.controls+[self.refresh_btn,self.run_btn,self.demo_btn]: w.setEnabled(False)
            self.stop_btn.setEnabled(True); self.status.setText('DEMO — synthetic signal' if demo else 'LIVE — hardware input')
        except Exception as e: self.err(e)
    def stop(self):
        if self.engine:
            try: self.engine.stop()
            except Exception as e: self.err(e)
            self.engine=None
        for w in self.controls+[self.refresh_btn,self.run_btn,self.demo_btn]: w.setEnabled(True)
        self.stop_btn.setEnabled(False); self.status.setText('Stopped — last trace retained')
    def find(self):
        if not self.engine: return self.err('Start measurement first')
        self.engine.commands.put(('find',None))
    def set_delay(self):
        if not self.engine: return self.err('Start measurement first')
        self.engine.commands.put(('delay',round(self.delay.value()*self.engine.fs/1000)))
    def tick(self):
        if self.engine:
            e=self.engine
            try:
                while True:
                    kind,value=e.results.get_nowait()
                    if kind=='error': self.err(value)
                    else:
                        lag,quality=value; self.delay.setValue(lag*1000/e.fs); self.live=None; self.last=None; self.clear_eq(); self.report.setPlainText(f'Delay: {self.delay.value():.3f} ms'+(f' | correlation {quality:.3f}' if quality is not None else ''))
            except queue.Empty: pass
            if e.stop_event.is_set(): self.stop(); return
            self.status.setText(f"{'DEMO' if self.demo else 'LIVE'} | REF {e.levels[0]:.1f} dBFS | MIC {e.levels[1]:.1f} dBFS | frames {e.frames} | gaps {e.dropped}"+(' | CLIP!' if e.clipping else ''))
            if e.latest is not self.last:
                self.last=e.latest; self.live=e.latest; self.redraw()
        try:
            while True:
                callback,ok,result=self.jobs.get_nowait(); self.busy=False
                if ok: callback(result)
                else: self.err(result)
        except queue.Empty: pass
    def redraw(self,*_):
        entries=[]
        if self.live is not None: entries.append(('live',self.live))
        for i,t in enumerate(self.traces):
            item=self.list.item(i)
            if item is not None and item.checkState()==C.Qt.CheckState.Checked: entries.append((f't{i}',t))
        desired=set()
        for id,t in entries:
            for k,g in self.plots.items():
                key=(id,k); desired.add(key); mask=t.f>0; y=getattr(t,k).copy(); y=y*100 if k=='coh' else y
                if k in ('mag','phase'): y[t.coh<.6]=np.nan
                if k=='phase': y[1:][np.abs(np.diff(y))>180]=np.nan
                if key not in self.curves: self.curves[key]=g.plot(pen=pg.mkPen(t.color,width=1.5),connect='finite')
                self.curves[key].setPen(pg.mkPen(t.color,width=1.5)); self.curves[key].setData(t.f[mask],y[mask])
        if self.preview:
            t,filters=self.preview; d,ph=eq_curve(t.f,t.fs,filters); mask=t.f>0
            for k,y in [('mag',t.mag+d),('phase',(t.phase+ph+180)%360-180)]:
                y=y.copy(); y[t.coh<.6]=np.nan
                if k=='phase': y[1:][np.abs(np.diff(y))>180]=np.nan
                key=('preview',k); desired.add(key)
                if key not in self.curves: self.curves[key]=self.plots[k].plot(pen=pg.mkPen('#ffffff',width=2,style=C.Qt.PenStyle.DashLine),connect='finite')
                self.curves[key].setData(t.f[mask],y[mask])
        for key in set(self.curves)-desired: self.plots[key[1]].removeItem(self.curves.pop(key))
    def add_trace(self,t):
        self.traces.append(t); item=Q.QListWidgetItem(t.name); item.setForeground(pg.mkColor(t.color)); item.setFlags(item.flags()|C.Qt.ItemFlag.ItemIsUserCheckable); item.setCheckState(C.Qt.CheckState.Checked); self.list.addItem(item); self.redraw()
    def capture(self):
        if self.live is None or (self.engine and (self.engine.frames<4 or self.engine.clipping)): return self.err('Wait for valid, unclipped measurement (4+ FFT frames)')
        if len(self.traces)>=200:return self.err('200 trace limit')
        name,ok=Q.QInputDialog.getText(self,'Capture','Name',text=f"{'DEMO ' if getattr(self,'demo',False) else ''}Trace {len(self.traces)+1}")
        if ok and name.strip(): self.add_trace(self.live.clone(name.strip(),COLORS[len(self.traces)%len(COLORS)]))
    def rename(self):
        i=self.list.currentRow()
        if i<0:return
        name,ok=Q.QInputDialog.getText(self,'Rename','Name',text=self.traces[i].name)
        if ok and name.strip(): self.traces[i].name=name.strip(); self.list.item(i).setText(name.strip())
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
                ts=storage.load(p); self.traces=[]; self.list.clear(); self.clear_eq()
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
    def clear_eq(self):self.filters=[]; self.preview=None; self.redraw()
    def auto_eq(self):
        try:
            t=self.chosen(); self.filters=propose_eq(t,self.lo.value(),self.hi.value(),self.target.value()); self.preview=(t,self.filters); self.redraw(); self.report.setPlainText('Cut-only PEQ | preview only\n'+json.dumps(self.filters,indent=2))
        except Exception as e:self.err(e)
    def align(self):
        try:
            items=sorted(self.list.row(x) for x in self.list.selectedItems())
            if len(items)!=2:raise ValueError('Ctrl-select 2 captures; set crossover Low / High. Same mic position and reference required.')
            a,b=[self.traces[i] for i in items]; result=align_pair(a,b,self.lo.value(),self.hi.value()); self.report.setPlainText(f'A: {a.name}\nB: {b.name}\n'+json.dumps(result,indent=2)+'\nProposal only. Verify by measuring combined response.')
        except Exception as e:self.err(e)
    def job(self,fn,callback):
        if self.busy:return self.err('Another background operation is running')
        self.busy=True
        def worker():
            try:self.jobs.put((callback,True,fn()))
            except Exception as e:self.jobs.put((callback,False,str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def ai_analysis(self):
        try:
            t=self.chosen(); key=self.key.text(); model=self.model.text(); lo,hi,target=self.lo.value(),self.hi.value(),self.target.value(); filters=propose_eq(t,lo,hi,target)
            if Q.QMessageBox.question(self,'AI API','Send selected measurement and name to OpenAI? API charges may apply.')!=Q.QMessageBox.StandardButton.Yes:return
            self.report.setPlainText('Analyzing…'); self.job(lambda:ai.analyze(t,filters,key,model,target,lo,hi),self.report.setPlainText)
        except Exception as e:self.err(e)
    def driver_dialog(self):
        if self.engine:return self.err('Stop measurement before driver operations')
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
    def closeEvent(self,event):self.stop(); event.accept()

if __name__=='__main__':
    app=Q.QApplication(sys.argv); app.setStyle('Fusion'); app.setStyleSheet('QWidget{background:#1a222c;color:#dce6ef;font-size:12px} QPushButton{background:#304354;border:1px solid #465b6d;padding:6px;border-radius:4px} QPushButton:hover{background:#3b5967} QPushButton:disabled{color:#778491} QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox,QListWidget,QPlainTextEdit{background:#101820;border:1px solid #374653;padding:4px}'); w=Window(); w.show(); sys.exit(app.exec())
