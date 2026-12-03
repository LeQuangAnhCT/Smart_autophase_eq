"""Guided live measurement; does not change speaker DSP or automate muting."""
import numpy as np
from PySide6 import QtWidgets as Q, QtCore as C, QtGui as G
from pathlib import Path
from smart_autophase.core.cross_import import load_captures
import pyqtgraph as pg
from smart_autophase.core.display_processing import break_phase_wrap
from smart_autophase.advisor.auto_cross import analyze, RCF_MODELS, TARGETS, complex_samples
from smart_autophase.core.dsp import eq_curve
from smart_autophase.core.measurement_quality import analysis_bins
from smart_autophase.advisor import analysis as advisor
import queue
from smart_autophase.ui.language_ui import message_text

CROSS_STYLE = """
QDialog#crossDialog { background:#202020; color:#eeeeee; }
QDialog#crossDialog QWidget { font-family:'Segoe UI'; font-size:13px; color:#eeeeee; background:transparent; }
QDialog#crossDialog QLabel#crossTitle { font-size:17px; font-weight:700; padding:4px 0; }
QDialog#crossDialog QLabel#crossMuted { color:#c3c3c3; font-size:12px; }
QDialog#crossDialog QLabel#crossStage { color:#e5e5e5; font-weight:600; padding:6px 0; }
QDialog#crossDialog QPushButton { background:#2c2c2c; border:1px solid #464646; border-radius:2px; padding:5px 10px; min-height:22px; color:#eeeeee; }
QDialog#crossDialog QPushButton:hover { background:#373737; border-color:#727272; }
QDialog#crossDialog QPushButton:disabled { background:#292929; color:#a0a0a0; border-color:#292929; }
QDialog#crossDialog QPushButton#crossAction { background:#e5e5e5; color:#202020; border:0; border-radius:2px; font-weight:600; min-height:22px; }
QDialog#crossDialog QPushButton#crossAction:disabled { background:#292929; color:#a0a0a0; }
QDialog#crossDialog QPushButton#dropSlot { background:#222222; border:1px solid #454545; border-radius:4px; font-size:13px; padding:13px; }
QDialog#crossDialog QPushButton#dropSlot:hover { border-color:#9b9b9b; background:#292929; }
QDialog#crossDialog QPushButton#dropSlot[loaded="true"] { border-color:#609883; background:#26312e; }
QDialog#crossDialog QTabBar::tab { background:transparent; color:#a9a9a9; border:0; padding:10px 16px; font-weight:600; }
QDialog#crossDialog QTabBar::tab:selected { color:#f5f5f5; border-bottom:2px solid #dedede; }
QDialog#crossDialog QComboBox, QDialog#crossDialog QLineEdit { background:#292929; color:#eee; border:1px solid #4b4b4b; border-radius:6px; padding:6px; }
QDialog#crossDialog QComboBox QAbstractItemView { background:#292929; color:#eee; selection-background-color:#454545; }
QDialog#crossDialog QFrame#emptyPlot { background:#222222; border:1px solid #454545; border-radius:6px; }
QDialog#crossDialog QPlainTextEdit { background:#252525; border:1px solid #454545; border-radius:7px; padding:7px; color:#eee; }
QDialog#crossDialog QCheckBox { spacing:8px; color:#eee; }
QDialog#crossDialog QCheckBox::indicator { width:17px; height:17px; border:1px solid #929292; border-radius:3px; background:#252525; }
QDialog#crossDialog QCheckBox::indicator:checked { background:#66b79c; border:1px solid #b6e2d2; }
"""
class DropSlot(Q.QPushButton):
    def __init__(self,role,wizard):
        super().__init__('＋ '+role+' · Kéo thả / chọn file')
        self.role=role; self.wizard=wizard; self.setAcceptDrops(True); self.setMinimumHeight(125); self.setObjectName('dropSlot'); self.setSizePolicy(Q.QSizePolicy.Policy.Expanding,Q.QSizePolicy.Policy.Fixed); self.setCursor(C.Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda:self.wizard.choose_capture(role))
    def dragEnterEvent(self,event):
        if event.mimeData().hasUrls() or event.source() is self.wizard.w.list:event.acceptProposedAction()
    def dropEvent(self,event):
        if event.source() is self.wizard.w.list:
            items=self.wizard.w.list.selectedItems()
            if len(items)==1:self.wizard.assign_capture(self.role,self.wizard.w.traces[self.wizard.w.list.row(items[0])])
            else:self.wizard.status.setText('Chọn đúng một đường đo để kéo.')
        elif event.mimeData().hasUrls():
            urls=event.mimeData().urls()
            if len(urls)==1 and urls[0].isLocalFile():self.wizard.import_capture(self.role,urls[0].toLocalFile())
            else:self.wizard.status.setText('Kéo một file vào mỗi ô loa.')
        event.acceptProposedAction()

class CrossWizard(Q.QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.w=parent; self.setObjectName('crossDialog'); self.setStyleSheet(CROSS_STYLE); self.setWindowTitle('Auto Cross / Auto EQ'); self.resize(850,620); self.setMinimumWidth(680)
        self.engine=None; self.locked=None; self.epoch=None; self.traces={}; self.pending=None; self.step=0; self.result=None
        layout=Q.QVBoxLayout(self); layout.setContentsMargins(18,16,18,16); layout.setSpacing(11)
        self.title=Q.QLabel('AUTO CROSS / AUTO EQ'); self.title.setObjectName('crossTitle'); layout.addWidget(self.title)
        self.mode=Q.QTabBar(); self.mode.addTab('2-Way'); self.mode.addTab('3-Way'); self.mode.setExpanding(False); layout.addWidget(self.mode)
        self.source=Q.QTabBar(); self.source.addTab('Dữ liệu đã lưu'); self.source.addTab('Đo trực tiếp'); self.source.setExpanding(False); layout.addWidget(self.source)
        self.options=Q.QWidget(); opt=Q.QVBoxLayout(self.options); opt.setContentsMargins(0,0,0,0); opt.setSpacing(6)
        bar=Q.QHBoxLayout(); opt.addLayout(bar)
        bar.addWidget(Q.QLabel('Target')); self.target=Q.QComboBox(); self.target.addItems(list(TARGETS)); bar.addWidget(self.target,1)
        bar.addWidget(Q.QLabel('Môi trường')); self.environment=Q.QComboBox(); self.environment.addItems(list(advisor.PROFILES)); self.environment.setCurrentText('Indoor / reflective'); bar.addWidget(self.environment,2)
        self.models=Q.QHBoxLayout(); opt.addLayout(self.models)
        layout.addWidget(self.options)
        self.import_panel=Q.QWidget(); self.import_layout=Q.QVBoxLayout(self.import_panel); self.import_layout.setContentsMargins(0,0,0,0); self.import_layout.setSpacing(7); layout.addWidget(self.import_panel)
        self.slots_row=Q.QHBoxLayout(); self.import_layout.addLayout(self.slots_row)
        self.image_note=Q.QLabel(); self.image_note.setWordWrap(True); self.image_note.setObjectName('crossMuted'); self.import_layout.addWidget(self.image_note)
        self.image_btn=Q.QPushButton('Xem ảnh tham khảo'); self.image_btn.clicked.connect(self.view_image); self.import_layout.addWidget(self.image_btn)
        self.images={}; self.slots={}
        self.stage=Q.QLabel(); self.stage.setObjectName('crossStage'); layout.addWidget(self.stage)
        self.instructions=Q.QLabel(); self.instructions.setWordWrap(True); layout.addWidget(self.instructions)
        self.confirm=Q.QCheckBox('Đã thực hiện thao tác và giữ nguyên gain, mic, REF'); layout.addWidget(self.confirm)
        row=Q.QHBoxLayout(); layout.addLayout(row)
        self.run=Q.QPushButton('Start / Stop'); self.run.clicked.connect(self.transport); row.addWidget(self.run)
        self.noise=Q.QPushButton('Pink Noise'); self.noise.clicked.connect(self.toggle_noise); row.addWidget(self.noise)
        self.action=Q.QPushButton(); self.action.setObjectName('crossAction'); self.action.clicked.connect(self.act); row.addWidget(self.action,1)
        self.back=Q.QPushButton('Quay lại'); self.back.clicked.connect(self.previous); row.addWidget(self.back)
        self.reset=Q.QPushButton('Làm lại'); self.reset.clicked.connect(self.restart); row.addWidget(self.reset)
        self.status=Q.QLabel(); self.status.setWordWrap(True); self.status.setObjectName('crossMuted'); layout.addWidget(self.status)
        self.empty=Q.QFrame(); self.empty.setObjectName('emptyPlot'); empty=Q.QVBoxLayout(self.empty); empty.setContentsMargins(16,22,16,22)
        self.empty_label=Q.QLabel('Phase / Magnitude / Coherence\nBiểu đồ xuất hiện khi có dữ liệu'); self.empty_label.setAlignment(C.Qt.AlignmentFlag.AlignCenter); self.empty_label.setObjectName('crossMuted'); empty.addWidget(self.empty_label); layout.addWidget(self.empty,1)
        self.phase=pg.PlotWidget(); self.mag=pg.PlotWidget()
        for plot,label in ((self.phase,'Phase (°)'),(self.mag,'Magnitude (dB)')):
            plot.setBackground('#191919'); plot.setLogMode(x=True,y=False); plot.showGrid(x=True,y=True,alpha=.2); plot.setLabel('left',label); plot.setXRange(np.log10(20),np.log10(20000),padding=0); plot.addLegend(); plot.getAxis('bottom').setTicks([[(float(np.log10(f)),f'{f/1000:g}k' if f>=1000 else f'{f:g}') for f in (20,31.5,63,125,250,500,1000,2000,4000,8000,16000)]]); layout.addWidget(plot,1)
        self.phase.setYRange(-180,180,padding=0); self.mag.setYRange(-30,20,padding=0)
        self.report=Q.QPlainTextEdit(); self.report.setReadOnly(True); self.report.setMaximumHeight(175); layout.addWidget(self.report)
        self.copy=Q.QPushButton('Sao chép kết quả'); self.copy.clicked.connect(lambda:Q.QApplication.clipboard().setText(self.report.toPlainText())); layout.addWidget(self.copy)
        self.source.currentChanged.connect(self.restart); self.mode.currentChanged.connect(self.restart); self.target.currentIndexChanged.connect(self.invalidate); self.environment.currentIndexChanged.connect(self.invalidate)
        self.timer=C.QTimer(self); self.timer.timeout.connect(self.poll); self.timer.start(200)
        layout.removeWidget(self.action); layout.addWidget(self.action)
        layout.removeWidget(self.copy); layout.addWidget(self.copy)
        self.restart()
    def saved_mode(self):return self.source.currentIndex()==0
    def choose_capture(self,role):
        choices=['Mở file…']+[f'{i+1}. {t.name} [{t.role}]' for i,t in enumerate(self.w.traces)]
        choice,ok=Q.QInputDialog.getItem(self,'Chọn '+role,'Đường đo đã lưu',choices,0,False)
        if not ok:return
        if choice==choices[0]:
            p,_=Q.QFileDialog.getOpenFileName(self,'Chọn dữ liệu '+role,'','Đường đo / ảnh (*.npz *.csv *.png *.jpg *.jpeg *.webp *.trf)')
            if p:self.import_capture(role,p)
        else:self.assign_capture(role,self.w.traces[choices.index(choice)-1])
    def assign_capture(self,role,t):
        self.traces[role]=t.clone(t.name,t.color); self.traces[role].role=role
        self.images.pop(role,None); self.result=None; self.report.clear(); self.update_slots(); self.draw()
    def import_capture(self,role,path):
        try:
            ext=Path(path).suffix.lower()
            if ext in ('.png','.jpg','.jpeg','.webp'):
                reader=G.QImageReader(path); size=reader.size()
                if not size.isValid() or size.width()*size.height()>24000000:raise ValueError('Ảnh không hợp lệ hoặc quá lớn')
                image=reader.read()
                if image.isNull():raise ValueError('Không đọc được ảnh')
                self.images[role]=(Path(path).name,image); self.traces.pop(role,None)
                self.result=None; self.report.clear(); self.update_slots(); self.draw(); return
            if ext=='.trf':raise ValueError('Chưa hỗ trợ TRF. Xuất dữ liệu số có Phase, Magnitude, Coherence và metadata delay.')
            traces=load_captures(path)
            if not traces:raise ValueError('File không có đường đo')
            if len(traces)>1:
                names=[f'{i+1}. {t.name}' for i,t in enumerate(traces)]
                name,ok=Q.QInputDialog.getItem(self,'Chọn đường đo',role,names,0,False)
                if not ok:return
                t=traces[names.index(name)]
            else:t=traces[0]
            self.assign_capture(role,t)
        except Exception as ex:self.fail(str(ex),getattr(ex,'code','FILE_INVALID'))
    def update_slots(self):
        for role,slot in self.slots.items():
            loaded=role in self.traces or role in self.images
            label=self.traces[role].name if role in self.traces else self.images[role][0]+' (ảnh)' if role in self.images else ''
            slot.setText(role+'\n\n'+('✓ '+label if loaded else '＋\nKéo thả file đường đo hoặc ảnh biểu đồ\nNPZ · CSV · PNG · JPG'))
            slot.setProperty('loaded',loaded); slot.style().unpolish(slot); slot.style().polish(slot)
        self.image_note.setText('Ảnh chỉ dùng đối chiếu trực quan; chưa trích xuất đường đo. Cần dữ liệu số để tính delay / EQ.' if self.images else 'Kéo Capture từ danh sách bên trái hoặc chọn NPZ / CSV.')
        self.image_btn.setVisible(bool(self.images))
        if self.saved_mode():
            self.confirm.setChecked(False); self.action.setEnabled(set(self.traces)==set(self.roles()))
            self.status.setText(f'{len(self.traces)}/{len(self.roles())} đường đo đã nạp' if self.traces or self.images else '')
            self.refresh_visibility()
    def view_image(self):
        if not self.images:return
        role,ok=Q.QInputDialog.getItem(self,'Ảnh tham khảo','Loa',list(self.images),0,False)
        if not ok:return
        name,image=self.images[role]; dialog=Q.QDialog(self); dialog.setWindowTitle(name)
        layout=Q.QVBoxLayout(dialog); label=Q.QLabel(); label.setPixmap(G.QPixmap.fromImage(image).scaled(1000,650,C.Qt.AspectRatioMode.KeepAspectRatio,C.Qt.TransformationMode.SmoothTransformation)); layout.addWidget(label); dialog.exec()
    def roles(self):return ['FULL','SUB'] if self.mode.currentIndex()==0 else ['MID','LOW','HIGH']
    def restart(self,*_):
        self.engine=None; self.locked=None; self.epoch=None; self.traces={}; self.pending=None; self.step=0; self.result=None; self.report.clear()
        while self.models.count():
            item=self.models.takeAt(0)
            if item.widget():item.widget().deleteLater()
        self.model_fields={}
        for role in self.roles():
            label=Q.QLabel(role); self.models.addWidget(label)
            combo=Q.QComboBox(); combo.setEditable(True); combo.addItems(['Custom / không rõ']+RCF_MODELS.get(role,RCF_MODELS['SUB'] if role=='LOW' else RCF_MODELS['FULL'])); self.models.addWidget(combo,1); self.model_fields[role]=combo
        while self.slots_row.count():
            item=self.slots_row.takeAt(0)
            if item.widget():item.widget().deleteLater()
        self.slots={}; self.images={}
        for role in self.roles():
            slot=DropSlot(role,self); self.slots[role]=slot; self.slots_row.addWidget(slot,1)
        self.refresh_stage(); self.draw(); self.update_slots()
    def invalidate(self,*_):
        self.result=None
        if self.saved_mode() or self.step>=len(self.roles())+2:self.report.clear(); self.draw()
    def refresh_visibility(self):
        ready=bool(self.traces)
        self.empty.setVisible(not ready)
        self.phase.setVisible(ready); self.mag.setVisible(ready)
        self.report.setVisible(bool(self.result)); self.copy.setVisible(bool(self.result))
        if self.saved_mode():
            self.options.setVisible(ready); self.confirm.setVisible(ready)
            self.stage.hide(); self.instructions.hide(); self.reset.setVisible(ready or bool(self.images))
        else:
            self.options.show(); self.stage.show(); self.instructions.show(); self.reset.show()
            self.empty_label.setText('Đặt micro và kiểm tra tín hiệu' if self.step==0 else 'Chờ dữ liệu đo hợp lệ')
        if self.saved_mode():self.empty_label.setText('Phase / Magnitude / Coherence\nBiểu đồ xuất hiện khi có dữ liệu')
    def refresh_stage(self):
        roles=self.roles(); final=len(roles)+2
        saved=self.saved_mode()
        self.import_panel.setVisible(saved); self.run.setVisible(not saved); self.noise.setVisible(not saved); self.back.setVisible(not saved)
        if saved:
            self.stage.setText('Nạp đường đo / Phân tích'); self.instructions.setText('Chọn từng loa, xác nhận cùng vị trí micro, REF và gain.')
            self.confirm.setVisible(True); self.confirm.setChecked(False); self.action.setText('Phân tích Auto Cross / EQ'); self.update_slots(); return
        names=['Đặt micro','Find Delay']+['Đo '+r for r in roles]+['Phân tích']
        self.stage.setText('  /  '.join(('▶ ' if i==self.step else '✓ ' if i<self.step else '')+n for i,n in enumerate(names)))
        self.confirm.setChecked(False); self.confirm.setVisible(self.step<final)
        if self.step==0:
            msg='Đặt mic tại vùng nghe đại diện, giữ nguyên vị trí. Kiểm tra REF loopback, gain và mức loa.'
            action='Tiếp tục'
        elif self.step==1:
            msg='Chỉ bật '+roles[0]+', tắt các loa còn lại. Start, bật Pink Noise, chờ dữ liệu ổn định.'
            action='Find Delay'
        elif self.step<final:
            role=roles[self.step-2]; msg='Chỉ bật '+role+', tắt '+', '.join(r for r in roles if r!=role)+'. Giữ nguyên delay tham chiếu. Xác nhận để xóa dữ liệu cũ và bắt đầu đo.'
            action='Đo & lưu '+role
        else:
            msg='Đề xuất từ đáp tuyến hiện tại. Không tự chỉnh DSP. Đo lại sau khi đổi crossover hoặc PEQ.'
            action='Phân tích'
        self.instructions.setText(msg); self.action.setText(action); self.action.setEnabled(True); self.back.setEnabled(self.step>0); self.status.clear(); self.refresh_visibility()
    def previous(self):
        if self.pending:return
        self.step=max(0,self.step-1)
        if self.step<2:self.locked=None; self.traces.clear()
        else:
            for r in self.roles()[self.step-2:]:self.traces.pop(r,None)
        self.result=None; self.report.clear(); self.refresh_stage(); self.draw()
    def transport(self):
        if self.w.audio_state=='running':self.w.stop()
        else:self.w.start(False)
    def toggle_noise(self):
        if self.w.noise_play.isEnabled():self.w.noise_play.setChecked(not self.w.noise_play.isChecked())
    def fail(self,msg,code='CROSS_FAILED'):
        self.pending=None; self.action.setEnabled(True)
        message,action=message_text(code,self.w.ui_language())
        self.status.setText(f'[{code}] {message}\n{action}')
        self.w.notify(code,msg)
    def act(self):
        if self.pending:return
        if self.saved_mode():
            if not self.confirm.isChecked():self.fail('Xác nhận cùng vị trí mic, REF và gain trước khi phân tích.','WRONG_STATE');return
            if self.w.audio_state!='idle':self.fail('Dừng đo trước khi phân tích.','WRONG_STATE');return
            try:
                self.result=analyze(dict(self.traces),self.mode.currentIndex()+2,self.target.currentText(),self.environment.currentText()); self.show_result()
            except Exception as ex:self.fail(str(ex),getattr(ex,'code','CROSS_FAILED'))
            return
        final=len(self.roles())+2
        if self.step==final:
            if self.w.audio_state!='idle':self.fail('Dừng đo trước khi phân tích để tránh ảnh hưởng âm thanh.','WRONG_STATE');return
            try:
                self.result=analyze(dict(self.traces),self.mode.currentIndex()+2,self.target.currentText(),self.environment.currentText()); self.show_result()
            except Exception as ex:self.fail(str(ex),getattr(ex,'code','CROSS_FAILED'))
            return
        if not self.confirm.isChecked():self.fail('Xác nhận thao tác trước khi tiếp tục.','WRONG_STATE');return
        if self.step==0:self.step+=1; self.refresh_stage(); return
        e=self.w.engine
        if e is None or self.w.audio_state!='running' or self.w.held or getattr(self.w,'demo',False):
            self.fail('Cần phép đo live đang chạy, không dùng Demo/Hold.','WRONG_STATE');return
        self.w.track_btn.setChecked(False)
        if self.step==1:
            if e.coherent_snapshot() is None:self.fail('Chờ REF/MIC ổn định và đủ FFT.','LOW_COHERENCE');return
            self.engine=e; self.epoch=e.input_epoch; self.pending=('find',e.dsp.delay,e.frames)
            try:e.commands.put_nowait(('find',None))
            except queue.Full:self.fail('Lệnh đo đang bận','COMMAND_BUSY');return
        else:
            if e is not self.engine or e.input_epoch!=self.epoch or e.dsp.delay!=self.locked:
                self.fail('Tham chiếu đã thay đổi hoặc mất mẫu. Làm lại từ Find Delay.');return
            self.pending=('reset',self.roles()[self.step-2],e.frames)
            try:e.commands.put_nowait(('cross_reset',None))
            except queue.Full:self.fail('Lệnh đo đang bận','COMMAND_BUSY');return
        self.action.setEnabled(False); self.status.setText('Đang đo…')
        self.deadline=__import__('time').monotonic()+25
    def audio_result(self,kind,value):
        if not self.pending:return
        if kind in ('error','negative_delay'):self.fail(str(value),getattr(value,'code','NEGATIVE_DELAY' if kind=='negative_delay' else 'CROSS_FAILED'));return
        if self.pending[0]=='find' and kind=='delay':
            lag,quality=value
            if quality is None or quality<.12:self.fail('Find Delay chưa đủ tin cậy');return
            self.locked=float(lag); self.pending=None; self.step+=1; self.refresh_stage()
        elif self.pending[0]=='reset' and kind=='cross_reset':
            self.pending=('capture',self.pending[1],0)
    def poll(self):
        if not self.isVisible() or self.saved_mode():return
        e=self.w.engine; self.noise.setText('Pink Noise ON' if self.w.noise_play.isChecked() else 'Pink Noise OFF')
        self.run.setText('Stop' if self.w.audio_state=='running' else 'Start')
        self.run.setEnabled(self.w.stop_btn.isEnabled() if self.w.audio_state=='running' else self.w.run_btn.isEnabled())
        self.noise.setEnabled(self.w.noise_play.isEnabled())
        self.mode.setEnabled(not bool(self.pending)); self.reset.setEnabled(not bool(self.pending)); self.back.setEnabled(not bool(self.pending) and self.step>0)
        if not self.pending:return
        if e is not self.engine or e is None or e.input_epoch!=self.epoch or e.stop_event.is_set() or self.w.held:
            self.fail('Mất kết nối hoặc dữ liệu gián đoạn. Làm lại phép đo.');return
        if __import__('time').monotonic()>self.deadline:self.fail('Hết thời gian chờ tín hiệu đủ coherence.');return
        if self.pending[0]!='capture':return
        if e.dsp.delay!=self.locked:self.fail('Delay tham chiếu đã thay đổi.');return
        t=e.coherent_snapshot()
        if t is None or e.frames<max(8,e.dsp.average_depth):return
        role=self.pending[1]; band={'SUB':(30,180),'FULL':(60,10000),'LOW':(30,500),'MID':(100,5000),'HIGH':(1000,16000)}[role]
        m=(t.f>=band[0])&(t.f<=band[1])
        if np.count_nonzero(m&analysis_bins(t,min_coherence=.8))<16:return
        snapshot=self.w.calibrated(t).clone(role+' / '+self.model_fields[role].currentText(),['#eac56b','#5dd6b1','#a4aff7'][self.roles().index(role)]); snapshot.role=role; self.traces[role]=snapshot
        self.pending=None; self.step+=1; self.refresh_stage(); self.draw()
    def draw(self):
        self.refresh_visibility(); self.phase.clear(); self.mag.clear()
        for t in self.traces.values():
            m=(t.f>=20)&(t.f<=20000)&analysis_bins(t,min_coherence=.8)
            f=t.f[t.f>0]; good=m[t.f>0]
            self.phase.plot(f,break_phase_wrap(np.where(good,t.phase[t.f>0],np.nan)),pen=pg.mkPen(t.color,width=1),name=t.role,connect='finite')
            self.mag.plot(f,np.where(good,t.mag[t.f>0],np.nan),pen=pg.mkPen(t.color,width=1),name=t.role,connect='finite')
    def show_result(self):
        self.draw(); lines=[]
        for p in self.result['pairs']:
            lines.append(p['low']+' / '+p['high'])
            if p['status']=='candidate':
                b=p['best']; lo,hi=p['range_hz']; lines.append(f"Điểm cắt thử: {b['hz']} Hz | vùng {lo}–{hi} Hz | Δpha {b['phase_deg']}° | coherence {b['coherence']:.0%}")
                for plot in (self.phase,self.mag):plot.addItem(pg.LinearRegionItem([np.log10(lo),np.log10(hi)],movable=False,brush=(60,190,140,30)))
            else:lines.append('Chưa tìm thấy vùng đồng pha đủ tin cậy: '+p['status'])
            a=p['alignment']
            if 'delay_a_ms' in a:lines.append(f"Delay tham khảo {p['low']}: {a['delay_a_ms']} ms / {p['high']}: {a['delay_b_ms']} ms | đảo cực {p['high']}: {a['invert_b']} | {a['status']}")
        for role,r in self.result['eq'].items():
            lines.append('PEQ '+role+' — '+r['status'])
            for p in r['filters']:lines.append(f"  {p['frequency']} Hz | {p['gain']:+g} dB | Q {p['q']}")
        lines.append('Chỉ đề xuất. Kiểm tra giới hạn loa, đo lại sau khi chỉnh DSP. 3-Way: delay từng cặp không phải nghiệm chung.')
        f=np.geomspace(20,min(20000,min(t.fs for t in self.traces.values())*.45),1200)
        h=[]; corrected=[]; valid=[]
        for role,t in self.traces.items():
            x,m,c,v=complex_samples(t,f,.8)
            filters=self.result['eq'][role]['filters']
            dm,dp=eq_curve(f,t.fs,filters)
            h.append(x); corrected.append(x*10**(dm/20)*np.exp(1j*np.deg2rad(dp))); valid.append(v)
            self.mag.plot(f,np.where(v,m+dm,np.nan),pen=pg.mkPen(t.color,width=1,style=C.Qt.PenStyle.DashLine),name=role+' PEQ',connect='finite')
        # Only show sum where every component is reliable, not an invented missing response.
        good=np.logical_and.reduce(valid)
        for values,color,label in ((h,'#e5edf1','Tổng dự kiến'),(corrected,'#78dcb5','Tổng + PEQ')):
            total=20*np.log10(np.maximum(abs(np.sum(values,axis=0)),1e-12))
            self.mag.plot(f,np.where(good,total,np.nan),pen=pg.mkPen(color,width=1.5),name=label,connect='finite')
        lines.append('Đường nét đứt: PEQ dự kiến. Tổng chỉ vẽ tại vùng tất cả đường đo đủ coherence.')
        self.report.setPlainText('\n'.join(lines)); self.refresh_visibility()
    def closeEvent(self,event):
        self.pending=None; self.action.setEnabled(True)
        if self.w.noise_play.isChecked():self.w.noise_play.setChecked(False)
        event.accept()
