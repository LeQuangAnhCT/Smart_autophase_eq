"""Vietnamese/English presentation layer. DSP and persisted identifiers stay unchanged."""
from PySide6 import QtCore as C, QtWidgets as Q
TRANSLATIONS = {
  "Speaker + REF loopback": "Loa + tham chiếu REF",
  "Speaker only": "Chỉ ngõ ra loa",
  "Output routing": "Định tuyến ngõ ra",
  "Input only (external generator)": "Chỉ đo (bộ phát ngoài)",
  "Stop, select output": "Dừng đo và chọn ngõ ra",
  "Paired output also carries pink noise. Connect the paired output to a line input with phantom power off; lower loudspeaker gain before enabling.": "Ngõ ra ghép cặp cũng phát nhiễu hồng. Nối vào cổng line, tắt phantom power và giảm gain loa trước khi bật phát.",
  "INPUT / OUTPUT": "ĐẦU VÀO / ĐẦU RA",
  "MEASUREMENT SETTINGS": "THÔNG SỐ ĐO",
  "Sound card": "Thiết bị âm thanh",
  "MIC — Measurement": "MIC — Micro đo",
  "REF — Reference": "REF — Tham chiếu",
  "Output device": "Thiết bị phát",
  "Speaker output": "Ngõ ra loa",
  "Focusrite routing preset": "Mẫu đấu nối Focusrite",
  "Check": "Kiểm tra",
  "Data bar": "Dữ liệu đo",
  "Control bar": "Điều khiển",
  "Narrowband RMS": "RMS dải hẹp",
  "Digital peak level (dBFS); limited to -10 dBFS. Lower amplifier gain before enabling.": "Mức đỉnh số dBFS, giới hạn −10 dBFS. Giảm gain ampli trước khi phát.",
  "File": "Tệp",
  "Config": "Cấu hình",
  "View": "Hiển thị",
  "Open session": "Mở phiên đo",
  "Save session": "Lưu phiên đo",
  "Export CSV": "Xuất CSV",
  "Exit": "Thoát",
  "Refresh devices": "Quét thiết bị",
  "Driver Manager": "Quản lý driver",
  "Transfer Function": "Hàm truyền",
  "TRANSFER FUNCTION": "HÀM TRUYỀN",
  "Spectrum": "Phổ tần số",
  "Spectrograph": "Phổ theo thời gian",
  "All plots": "Tất cả đồ thị",
  "Reset zoom": "Đặt lại thu phóng",
  "Session Data": "Dữ liệu đo",
  "SESSION": "PHIÊN ĐO",
  "Check: show trace / Ctrl: multi-select": "Tích để hiện đường đo / Ctrl để chọn nhiều",
  "Set role on selected": "Gán loại loa đã chọn",
  "Capture": "Lưu đường đo",
  "Rename": "Đổi tên",
  "Change color…": "Đổi màu…",
  "Trace color": "Màu đường đo",
  "Delete": "Xóa",
  "Open": "Mở",
  "Save": "Lưu",
  "Sample rate (Hz)": "Tần số mẫu (Hz)",
  "FFT size": "Cỡ FFT",
  "Min. coherence": "Độ tin cậy tối thiểu",
  "Clarity": "Độ rõ",
  "Stable display": "Hiển thị mượt",
  "Phase": "Pha",
  "Magnitude": "Biên độ",
  "Coherence": "Độ tin cậy",
  "Spectrum / Rta": "Phổ / RTA",
  "Phase (deg)": "Pha (độ)",
  "Level (dB)": "Mức (dB)",
  "Frequency (Hz)": "Tần số (Hz)",
  "Time (ms)": "Thời gian (ms)",
  "Relative (%)": "Tương đối (%)",
  "Coherence (%)": "Độ tin cậy (%)",
  "IMPULSE / BAND-LIMITED TF": "ĐÁP ỨNG XUNG / HÀM TRUYỀN",
  "No valid transfer function": "Chưa có hàm truyền hợp lệ",
  "Real Time": "Đo trực tiếp",
  "Impulse": "Đáp ứng xung",
  "Max RMS": "RMS tối đa",
  "Averaging Depth:": "Số lần lấy trung bình:",
  "▶": "▶",
  "Track": "Bám trễ",
  "Timer": "Bộ đếm",
  "Delay": "Độ trễ",
  "Find": "Tìm",
  "Set": "Áp dụng",
  "+ TF Engine": "+ Cấu hình đo",
  "Demo": "Đo thử",
  "Analysis / Report": "Phân tích / Báo cáo",
  "Signal Generator": "Bộ phát tín hiệu",
  "Pink Noise": "Nhiễu hồng",
  "Off": "Tắt",
  "On": "Bật",
  "Output": "Ngõ ra",
  "Select matching output": "Chọn ngõ ra phù hợp",
  "Enable generator on Run": "Cho phép phát khi bắt đầu đo",
  "Choose output before Run": "Chọn ngõ ra trước khi đo",
  "Smart AutoPhase EQ — Configuration / Analysis": "Smart AutoPhase EQ — Cấu hình / Phân tích",
  "Measure": "Đo lường",
  "INPUT DEVICE": "THIẾT BỊ ĐẦU VÀO",
  "Connect or select audio interface": "Kết nối hoặc chọn sound card",
  "Automatically select sound card": "Tự động chọn sound card",
  "Detecting installed audio endpoints…": "Đang tìm thiết bị âm thanh…",
  "Refresh / Auto detect": "Quét / Tự nhận diện",
  "Safe audio mode · ASIO disabled": "Chế độ an toàn · Tắt ASIO",
  "Swap REF / MIC": "Đổi REF / MIC",
  "Check routing / delay (no change)": "Kiểm tra đấu nối / trễ (không thay đổi)",
  "REF = electrical stimulus; MIC = measured response. Compare the physical input numbers with Smaart.": "REF = tín hiệu tham chiếu điện; MIC = tín hiệu mic đo. Kiểm tra số cổng vật lý.",
  "Also send to paired output (REF loopback)": "Phát cả ngõ ra tham chiếu (loopback REF)",
  "Preset: MIC 1 / REF 2 / OUT 2 + loopback OUT 1": "Mẫu đấu nối: MIC 1 / REF 2 / loa OUT 2 / loopback OUT 1",
  "Set output and level in the Signal Generator control strip. Stop before changing routing.": "Chọn ngõ ra và mức phát tại bộ phát tín hiệu. Dừng đo trước khi đổi đấu nối.",
  "Reference (electrical loopback)": "Tham chiếu (loopback điện)",
  "Measurement (microphone)": "Đo lường (micro)",
  "EQ / Phase": "EQ / Pha",
  "TARGET / CROSSOVER": "MỤC TIÊU / PHÂN TẦN",
  "Low": "Tần số thấp",
  "High": "Tần số cao",
  "Target": "Mức mục tiêu",
  "Auto EQ / Preview": "EQ tự động / Xem trước",
  "Align 2 traces": "Căn chỉnh 2 đường đo",
  "Clear EQ": "Xóa EQ",
  "System": "Hệ thống",
  "SYSTEM ANALYSIS": "PHÂN TÍCH HỆ THỐNG",
  "Same mic / reference / gain / clock": "Cùng mic / tham chiếu / gain / clock",
  "Analyze after capture / stop": "Phân tích sau khi lưu / dừng",
  "Analyze selected (1–8)": "Phân tích đã chọn (1–8)",
  "Clear highlights": "Xóa đánh dấu",
  "SYNTHETIC TEST DATA": "DỮ LIỆU GIẢ LẬP",
  "Load synthetic case": "Mở tình huống giả lập",
  "AI ANALYSIS": "PHÂN TÍCH AI",
  "Model": "Mô hình",
  "Analyze selected system": "Phân tích hệ thống đã chọn",
  "Report": "Báo cáo",
  "Close": "Đóng",
  "Audio settings": "Cài đặt âm thanh",
  "System analysis": "Phân tích hệ thống",
  "Stopped": "Đã dừng",
  "Reset Avg": "Đặt lại trung bình",
  "Spectrum View": "Xem phổ",
  "TF View": "Xem hàm truyền",
  "Live Spectrograph — MIC RMS/bin": "Phổ trực tiếp — MIC RMS/bin",
  "Seconds ago": "Số giây trước",
  "Clear history": "Xóa lịch sử",
  "HOLD — display frozen; generator muted": "GIỮ — đóng băng đồ thị; tắt phát tín hiệu",
  "Ready · Run, then On": "Sẵn sàng · Bắt đầu đo rồi bật phát",
  "No matching audio output": "Không tìm thấy ngõ ra phù hợp",
  "Enable generator before Run": "Cho phép bộ phát trước khi đo",
  "Playing pink noise": "Đang phát nhiễu hồng",
  "Muted · press On": "Đã tắt tiếng · Nhấn Bật",
  "Demo · no output": "Đo thử · Không phát âm thanh",
  "Stop, select output & enable generator": "Dừng đo, chọn ngõ ra và cho phép bộ phát",
  "DEMO — synthetic signal": "ĐO THỬ — tín hiệu giả lập",
  "LIVE — hardware input": "ĐANG ĐO — tín hiệu thiết bị thật",
  "Audio fault — restart application": "Lỗi âm thanh — khởi động lại ứng dụng",
  "Stopped — driver cooldown (3 s)": "Đã dừng — chờ driver (3 giây)",
  "Measurement command busy": "Đang xử lý lệnh đo",
  "Preset applied. Generator remains muted until Run then On.": "Đã chọn mẫu đấu nối. Bộ phát vẫn tắt cho tới khi bắt đầu đo và bật phát.",
  "Ready — stopped": "Sẵn sàng — đã dừng",
  "Audio interrupted — see report": "Gián đoạn âm thanh — xem báo cáo",
  "Waiting for continuous REF/MIC signal and averaging": "Đang chờ tín hiệu REF/MIC liên tục và lấy trung bình",
  "Insufficient coherent data for impulse preview": "Không đủ dữ liệu tin cậy để xem đáp ứng xung",
  "Show all traces": "Hiện mọi đường đo",
  "Hide all traces": "Ẩn mọi đường đo",
  "Select all": "Chọn tất cả",
  "Clear selection": "Bỏ chọn",
  "Name": "Tên",
  "Inventory": "Danh sách thiết bị",
  "Scan updates": "Tìm bản cập nhật",
  "Cancel": "Hủy",
  "Run hardware measurement": "Bắt đầu đo bằng sound card",
  "Stop measurement": "Dừng đo",
  "Find measurement delay": "Tìm độ trễ phép đo",
  "Apply measurement compensation": "Áp dụng bù trễ",
  "Audio configuration": "Cấu hình âm thanh",
  "Trace visibility and selection": "Ẩn hiện và chọn đường đo",
  "Stop measurement before changing sample rate": "Dừng đo trước khi đổi tần số mẫu",
  "350 ms visual smoothing only; captures and export remain raw": "Làm mượt hiển thị 350 ms; dữ liệu lưu và xuất giữ nguyên",
  "Fractional octave display smoothing; does not change captured data": "Làm mượt theo octave; không đổi dữ liệu đo",
  "Band-limited pink noise": "Nhiễu hồng giới hạn dải tần",
  "Choose playback endpoint before Run": "Chọn thiết bị phát trước khi bắt đầu đo",
  "Reset maximum RMS": "Đặt lại RMS tối đa",
  "Synthetic signal; does not open hardware": "Tín hiệu giả lập; không mở thiết bị thật",
  "CURSOR": "CON TRỎ",
  "Start": "Bắt đầu",
  "Stop": "Dừng",
  "Hold": "Giữ",
  "Language": "Ngôn ngữ",
  "English": "Tiếng Anh",
  "Vietnamese": "Tiếng Việt"
}
REVERSE = {v:k for k,v in TRANSLATIONS.items()}
class LanguageUI(C.QObject):
    def __init__(self, window, button):
        super().__init__(window)
        self.window=window
        self.button=button
        self.settings=C.QSettings('SmartAutoPhaseEQ','Preferences')
        self.vi=self.settings.value('language','vi')!='en'
        self.timer=C.QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(250)
        button.clicked.connect(self.toggle)
        self.refresh()
    def toggle(self):
        self.vi=not self.vi
        self.settings.setValue('language','vi' if self.vi else 'en')
        self.refresh()
    def tr_text(self, text):
        if not text: return text
        mapping=TRANSLATIONS if self.vi else REVERSE
        if text in mapping: return mapping[text]
        for key in ('CURSOR','Max RMS'):
            source=key if self.vi else TRANSLATIONS[key]
            dest=TRANSLATIONS[key] if self.vi else key
            if text.startswith(source+' '): return dest+text[len(source):]
        return text
    def apply(self, obj, getter, setter):
        value=getattr(obj,getter)()
        translated=self.tr_text(value)
        if value!=translated: getattr(obj,setter)(translated)
    def refresh(self):
        self.button.setText('VI / EN · '+('VI' if self.vi else 'EN'))
        self.button.setToolTip('Chuyển sang tiếng Anh' if self.vi else 'Switch to Vietnamese')
        for w in self.window.findChildren(Q.QWidget):
            if w is self.button: continue
            if isinstance(w,(Q.QLabel,Q.QAbstractButton)): self.apply(w,'text','setText')
            if isinstance(w,Q.QMenu): self.apply(w,'title','setTitle')
            if isinstance(w,Q.QDialog): self.apply(w,'windowTitle','setWindowTitle')
            if isinstance(w,Q.QTabWidget):
                for i in range(w.count()):
                    t=w.tabText(i); v=self.tr_text(t)
                    if v!=t:w.setTabText(i,v)
            if isinstance(w,Q.QComboBox):
                self.apply(w,'placeholderText','setPlaceholderText')
            self.apply(w,'toolTip','setToolTip')
        from PySide6.QtGui import QAction
        for a in self.window.findChildren(QAction): self.apply(a,'text','setText')
        # Only presentation combos whose items carry numeric data or have no
        # business-logic string comparisons are translated.
        for w in [*self.window.smoothing.values(),self.window.rta_bands,self.window.noise_type]:
            old=w.blockSignals(True)
            try:
                for i in range(w.count()):
                    t=w.itemText(i)
                    if ' octave' in t and self.vi: v=t.replace(' octave',' quãng tám')
                    elif ' quãng tám' in t and not self.vi: v=t.replace(' quãng tám',' octave')
                    else:v=self.tr_text(t)
                    if v!=t:w.setItemText(i,v)
            finally:w.blockSignals(old)
        for kind,g in self.window.plots.items():
            for side in ('left','bottom','right'):
                axis=g.getAxis(side)
                t=axis.labelText
                v=self.tr_text(t)
                if t!=v:axis.setLabel(v)
        for side in ('left','bottom'):
            axis=self.window.impulse.getAxis(side)
            t=axis.labelText; v=self.tr_text(t)
            if t!=v:axis.setLabel(v)
