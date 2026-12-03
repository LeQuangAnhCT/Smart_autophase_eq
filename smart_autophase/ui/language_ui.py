"""Vietnamese/English presentation layer. DSP and persisted identifiers stay unchanged."""
from PySide6 import QtCore as C, QtWidgets as Q
TRANSLATIONS = {
    'Help': 'Trợ giúp',
    'Safe Audio': 'Âm thanh an toàn',
    'ASIO is disabled in this session.': 'ASIO đã tắt trong phiên này.',
    'Export support report…': 'Xuất báo cáo hỗ trợ…',
    'JSON report (*.json)': 'Báo cáo JSON (*.json)',
    'Open release page…': 'Mở trang phát hành…',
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
  "Data bar": "Thanh dữ liệu",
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
  "At 0%, show available bins with positive coherence. The plot uses raw coherence where available. EQ and Capture use measurement quality checks.": "Ở 0%, hiển thị các điểm có coherence dương. Đồ thị dùng coherence thô khi có. EQ và Lưu đường đo dùng bộ kiểm tra chất lượng phép đo.",
  "Min. coherence sets the bright trace. Clarity reveals finite bins below it as a dim trace. At 100%, all bins with positive coherence can be shown. Display only.": "Độ tin cậy tối thiểu đặt ngưỡng đường đậm. Độ rõ mở thêm các điểm hữu hạn dưới ngưỡng bằng đường mờ. Ở 100%, có thể hiện mọi điểm có độ tin cậy dương. Chỉ ảnh hưởng hiển thị.",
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
  "Stopping audio — waiting for driver": "Đang dừng âm thanh — chờ driver",
  "Driver shutdown pending — Run locked": "Driver chưa đóng xong — khóa bắt đầu đo",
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
  "Vietnamese": "Tiếng Việt",
  "200 trace limit": "Giới hạn 200 đường đo",
  "60 s history · newest at top · -100 to -20 dBFS RMS/bin · blank = no new FFT": "Lịch sử 60 giây · mới nhất ở trên · −100 đến −20 dBFS RMS/bin · trống = chưa có FFT mới",
  "API key is required": "Cần nhập API key",
  "Another background operation is running": "Một tác vụ nền khác đang chạy",
  "Auto Cross": "Phân tần tự động",
  "CURSOR     — Hz      — dB      — °": "CON TRỎ     — Hz      — dB      — °",
  "Connect a matching two-channel output device first": "Kết nối ngõ ra hai kênh phù hợp trước",
  "Detect Windows audio hardware / installed ASIO drivers. Scan and download applicable audio drivers from Windows Update; no automatic installation.": "Nhận diện thiết bị âm thanh Windows và driver ASIO đã cài. Quét và tải driver phù hợp từ Windows Update; không tự cài đặt.",
  "Max RMS —": "RMS tối đa —",
  "No dedicated 2-channel sound card detected. Connect the interface and allow Windows to recognize it. Manual input selection remains available.": "Chưa nhận diện sound card hai kênh chuyên dụng. Kết nối thiết bị và chờ Windows nhận; vẫn có thể chọn đầu vào thủ công.",
  "Phase: green aligned, amber attention, red cancellation risk. Mag: amber peak, purple dip, gray low coherence.": "Pha: xanh đồng pha, vàng cần xem xét, đỏ nguy cơ triệt tiêu. Biên độ: vàng là đỉnh, tím là lõm, xám là coherence thấp.",
  "Resume live measurement before capture": "Tiếp tục phép đo trước khi lưu đường đo",
  "SPL": "SPL",
  "Start measurement first": "Bắt đầu đo trước",
  "Stop measurement first": "Dừng đo trước",
  "TF 1": "TF 1",
  "VI / EN": "VI / EN",
  "Wait for audio shutdown or restart the app before driver operations": "Chờ dừng âm thanh hoặc khởi động lại ứng dụng trước khi thao tác driver",
  "Wait for the current background operation to finish": "Chờ tác vụ nền hiện tại hoàn tất",
  "Wait for valid coherent REF/MIC measurement (4+ FFT frames)": "Chờ phép đo REF/MIC đủ coherence (ít nhất 4 khung FFT)",
  "Windows device change detected. If the new interface is missing, restart this app to reload audio endpoints.": "Windows phát hiện thay đổi thiết bị. Nếu thiếu thiết bị mới, khởi động lại ứng dụng để nạp lại danh sách âm thanh.",
  "dB +": "dB +",
  "dB −": "dB −",
  "dBFS RMS": "dBFS RMS",
  "AUTO CROSS / AUTO EQ": "PHÂN TẦN / EQ TỰ ĐỘNG",
  "Select each speaker and confirm the same microphone position, REF and gain.": "Chọn từng loa, xác nhận cùng vị trí micro, REF và gain.",
  "Drag exactly one capture.": "Chọn đúng một đường đo để kéo.",
  "Wait for stable REF/MIC and enough FFT frames.": "Chờ REF/MIC ổn định và đủ FFT.",
  "A running live measurement is required; Demo/Hold is unavailable.": "Cần phép đo live đang chạy, không dùng Demo/Hold.",
  "Reference delay changed.": "Delay tham chiếu đã thay đổi.",
  "Stop measurement before analysis to avoid audio disruption.": "Dừng đo trước khi phân tích để tránh ảnh hưởng âm thanh.",
  "Stop measurement before analysis.": "Dừng đo trước khi phân tích.",
  "Find Delay confidence is too low": "Find Delay chưa đủ tin cậy",
  "Timed out waiting for coherent signal.": "Hết thời gian chờ tín hiệu đủ coherence.",
  "Drop one file into each speaker slot.": "Kéo một file vào mỗi ô loa.",
  "Restart wizard": "Làm lại",
  "Measurement queue is busy": "Lệnh đo đang bận",
  "Environment": "Môi trường",
  "Connection lost or input interrupted. Restart measurement.": "Mất kết nối hoặc dữ liệu gián đoạn. Làm lại phép đo.",
  "Load captures / Analyze": "Nạp đường đo / Phân tích",
  "Phase / Magnitude / Coherence\nPlots appear when data is available": "Phase / Magnitude / Coherence\nBiểu đồ xuất hiện khi có dữ liệu",
  "Analyze Auto Cross / EQ": "Phân tích Auto Cross / EQ",
  "Back": "Quay lại",
  "Copy results": "Sao chép kết quả",
  "Start / Stop": "Bắt đầu / Dừng",
  "Reference changed or samples were lost. Restart from Find Delay.": "Tham chiếu đã thay đổi hoặc mất mẫu. Làm lại từ Find Delay.",
  "View reference image": "Xem ảnh tham khảo",
  "Confirm the same microphone position, REF and gain before analysis.": "Xác nhận cùng vị trí mic, REF và gain trước khi phân tích.",
  "Confirm the operation before continuing.": "Xác nhận thao tác trước khi tiếp tục.",
  "Measuring…": "Đang đo…",
  "Operation completed; gain, microphone and REF are unchanged": "Đã thực hiện thao tác và giữ nguyên gain, mic, REF",
  "Analyzing with AI…": "Đang phân tích bằng AI…",
  "Action blocked during Hold/Capture": "Thao tác bị chặn khi Giữ hoặc Lưu đường đo",
  "Load mic calibration…": "Nạp hiệu chuẩn micro…",
  "Clear mic calibration": "Bỏ hiệu chuẩn micro",
  "No mic calibration": "Chưa có hiệu chuẩn micro",
  "Mic TF calibration": "Hiệu chuẩn hàm truyền micro",
  "Mic calibration value meaning": "Ý nghĩa giá trị hiệu chuẩn micro",
  "Select the meaning of the file values": "Chọn ý nghĩa các giá trị trong tệp",
  "Measured microphone response (subtract)": "Đáp tuyến micro đã đo (trừ đi)",
  "Correction gains (add)": "Gain hiệu chỉnh (cộng vào)",
  "Average selected positions for EQ": "Trung bình các vị trí đã chọn để EQ",
  "Position average": "Trung bình vị trí",
  "Magnitude-only position average; no phase or impulse": "Trung bình vị trí chỉ có biên độ; không có pha hay đáp ứng xung",
  "Electrical loopback check": "Kiểm tra loopback điện"
}
def _message(level, en, vi, action_en, action_vi):
    return {'level': level, 'en': (en, action_en), 'vi': (vi, action_vi)}


MESSAGE_TEXTS = {
    'OPERATION_FAILED': _message('ERROR', 'The operation could not be completed.', 'Không hoàn tất được thao tác.', 'Review the report and retry with valid data.', 'Kiểm tra báo cáo và thử lại với dữ liệu hợp lệ.'),
    'INVALID_INPUT': _message('ERROR', 'Invalid measurement parameters.', 'Thông số đo không hợp lệ.', 'Check sample rate, FFT, frequency range, target and buffer.', 'Kiểm tra tần số mẫu, FFT, dải tần, mục tiêu và bộ đệm.'),
    'NO_DEVICE': _message('WARNING', 'No audio interface is selected.', 'Chưa chọn thiết bị âm thanh.', 'Connect the interface, refresh devices and select two distinct inputs.', 'Kết nối thiết bị, quét lại và chọn hai ngõ vào khác nhau.'),
    'DEVICE_LOST': _message('ERROR', 'Audio input was interrupted or the device was lost.', 'Đầu vào âm thanh bị gián đoạn hoặc mất thiết bị.', 'Check the interface and USB connection; restart measurement after cooldown.', 'Kiểm tra thiết bị và kết nối USB; đo lại sau thời gian chờ.'),
    'SAMPLE_RATE_MISMATCH': _message('ERROR', 'Input and output sample rates are incompatible.', 'Tần số mẫu đầu vào và đầu ra không tương thích.', 'Select the native sample rate on both endpoints, or use input-only mode.', 'Chọn cùng tần số mẫu gốc cho hai đầu hoặc dùng chế độ chỉ đo.'),
    'AUDIO_START': _message('ERROR', 'The audio stream could not start.', 'Không khởi động được luồng âm thanh.', 'Check routing and driver settings; try Safe Audio or input-only mode.', 'Kiểm tra đấu nối và driver; thử Safe Audio hoặc chế độ chỉ đo.'),
    'AUDIO_STOP': _message('ERROR','A native audio shutdown step failed.','Một bước đóng luồng âm thanh bị lỗi.','Wait for cooldown before trying Run. If the interface stays unavailable, reconnect USB or restart the app.','Chờ hết thời gian chờ rồi thử Chạy. Nếu interface chưa nhận, cắm lại USB hoặc khởi động lại ứng dụng.'),
    'AUDIO_STOP_PENDING': _message('WARNING','The audio driver is still closing.','Driver âm thanh vẫn đang đóng luồng.','Wait for the driver before reopening. If it remains stuck, reconnect USB or restart the app.','Chờ driver đóng xong rồi mở lại. Nếu vẫn bị kẹt, cắm lại USB hoặc khởi động lại ứng dụng.'),
    'AUDIO_STOP_LIMIT': _message('CRITICAL','Audio shutdown has failed repeatedly.','Đóng luồng âm thanh lỗi nhiều lần liên tiếp.','Reconnect the USB interface or restart the app. Review the stop reason in the report and audio.log.','Cắm lại interface USB hoặc khởi động lại ứng dụng. Xem mã lý do trong báo cáo và audio.log.'),
    'DSP_BLOCK_DROPPED': _message('WARNING','An invalid measurement block was dropped.','Đã bỏ một khối dữ liệu đo không hợp lệ.','Averaging restarts with a good block. The pink-noise output keeps running.','Lấy trung bình lại khi có khối tốt. Bộ phát nhiễu hồng vẫn chạy.'),
    'DSP_STOPPED': _message('ERROR','Measurement errors exceeded the consecutive error limit.','Lỗi đo liên tiếp đã vượt giới hạn.','Output was faded before closing the stream. Review audio.log before trying again.','Đầu ra đã giảm dần trước khi đóng luồng. Xem audio.log trước khi thử lại.'),
    'WEAK_SIGNAL': _message('WARNING', 'REF or MIC has no usable excitation.', 'REF hoặc MIC chưa có tín hiệu kích thích sử dụng được.', 'Check routing and input gain; trust per-bin coherent SNR, not loudness alone.', 'Kiểm tra đấu nối và gain; đánh giá SNR coherent theo bin, không chỉ mức âm.'),
    'CLIPPING': _message('WARNING', 'Input clipping invalidates the transfer measurement.', 'Đầu vào clipping làm mất hiệu lực phép đo hàm truyền.', 'Lower input gain and wait for fresh continuous averages.', 'Giảm gain đầu vào và chờ dữ liệu trung bình liên tục mới.'),
    'LOW_COHERENCE': _message('WARNING', 'Measurement coherence is too low.', 'Coherence của phép đo quá thấp.', 'Check REF/MIC routing, ambient noise and averaging before capture or EQ.', 'Kiểm tra REF/MIC, nhiễu môi trường và lấy trung bình trước khi lưu hoặc EQ.'),
    'NEGATIVE_DELAY': _message('WARNING', 'MIC arrives before REF; REF/MIC may be reversed.', 'MIC đến trước REF; có thể đã đảo REF/MIC.', 'Verify routing and reference latency. Automatic compensation was not applied.', 'Kiểm tra đấu nối và trễ đường REF. Chưa tự áp dụng bù trễ.'),
    'INPUT_GAP': _message('WARNING', 'Input samples were lost; measurement averages were invalidated.', 'Mất mẫu đầu vào; dữ liệu trung bình đã bị vô hiệu.', 'Check USB/driver settings and wait for continuous input.', 'Kiểm tra USB/driver và chờ đầu vào liên tục.'),
    'OUTPUT_UNDERRUN': _message('WARNING', 'The generator output underrun counter increased.', 'Bộ đếm thiếu dữ liệu đầu ra bộ phát đã tăng.', 'Check the driver, native sample rate and system load; remeasure if needed.', 'Kiểm tra driver, tần số mẫu gốc và tải máy; đo lại khi cần.'),
    'QUEUE_GAP': _message('WARNING', 'The DSP input queue overflowed.', 'Hàng đợi dữ liệu đầu vào DSP bị đầy.', 'Reduce workload and wait for fresh measurement averages.', 'Giảm tải máy và chờ dữ liệu trung bình mới.'),
    'COMMAND_BUSY': _message('INFO', 'The measurement command queue is busy.', 'Hàng đợi lệnh đo đang bận.', 'Wait for the current command to finish.', 'Chờ lệnh hiện tại hoàn tất.'),
    'WRONG_STATE': _message('WARNING', 'This action is unavailable in the current measurement state.', 'Thao tác không khả dụng ở trạng thái đo hiện tại.', 'Start or resume measurement, or wait for the active operation to finish.', 'Bắt đầu hoặc tiếp tục đo, hoặc chờ thao tác hiện tại hoàn tất.'),
    'ASIO_CONFIRM': _message('WARNING', 'Use the native ASIO driver for this session?', 'Dùng driver ASIO gốc trong phiên này?', 'If Windows has restarted during measurement, choose No and use WASAPI or Demo until the driver is checked.', 'Nếu Windows từng tự khởi động lại khi đo, chọn Không và dùng WASAPI hoặc Demo tới khi kiểm tra driver.'),
    'NOISE_CONFIRM': _message('WARNING', 'Enable audible pink noise on the selected outputs?', 'Bật nhiễu hồng có âm thanh trên các ngõ ra đã chọn?', 'Lower amplifier/loudspeaker gain first; verify speaker and REF loopback wiring.', 'Giảm gain ampli/loa trước; kiểm tra ngõ ra loa và dây loopback REF.'),
    'FILE_INVALID': _message('ERROR', 'The measurement file is corrupt or contains invalid data.', 'Tệp đo bị hỏng hoặc chứa dữ liệu không hợp lệ.', 'Open a valid NPZ/CSV export; the current session has been retained.', 'Mở bản xuất NPZ/CSV hợp lệ; phiên hiện tại được giữ lại.'),
    'FILE_VERSION': _message('ERROR', 'The project version is unsupported.', 'Phiên bản tệp dự án chưa được hỗ trợ.', 'Use a supported export; do not edit the version field to bypass validation.', 'Dùng bản xuất được hỗ trợ; không sửa trường phiên bản để bỏ kiểm tra.'),
    'FILE_TOO_LARGE': _message('ERROR', 'The file exceeds the import limits.', 'Tệp vượt giới hạn nhập dữ liệu.', 'Export fewer traces or fewer samples and retry.', 'Xuất ít đường đo hoặc ít mẫu hơn rồi thử lại.'),
    'FILE_WRITE': _message('ERROR', 'The file could not be saved.', 'Không lưu được tệp.', 'Check the destination folder, permissions and available disk space; unsaved changes are retained.', 'Kiểm tra thư mục đích, quyền ghi và dung lượng trống; thay đổi chưa lưu được giữ lại.'),
    'API_CONSENT': _message('INFO', 'Send the selected measurement data to OpenAI?', 'Gửi dữ liệu đo đã chọn tới OpenAI?', 'The data include trace names, roles, SYNTH flags, sample rates, delays, sampled frequency/magnitude/phase/coherence, position counts when averaged, environment, target and local DSP/PEQ reports. No raw audio is sent. API charges may apply.', 'Dữ liệu gồm tên, vai trò, nhãn SYNTH, tần số mẫu, độ trễ, các điểm tần số/biên độ/pha/coherence, số vị trí nếu đã trung bình, môi trường, mục tiêu và báo cáo DSP/PEQ cục bộ. Không gửi âm thanh thô. Có thể phát sinh phí API.'),
    'API_NETWORK': _message('ERROR', 'The OpenAI service could not be reached.', 'Không kết nối được dịch vụ OpenAI.', 'Check the network and retry. Local measurements remain available.', 'Kiểm tra mạng và thử lại. Các phép đo cục bộ vẫn sử dụng được.'),
    'API_FAILURE': _message('ERROR', 'The AI request failed or returned an invalid response.', 'Yêu cầu AI thất bại hoặc trả về dữ liệu không hợp lệ.', 'Check the API account/model and retry; do not treat an incomplete answer as measurement advice.', 'Kiểm tra tài khoản API/mô hình rồi thử lại; không dùng câu trả lời thiếu làm tư vấn đo.'),
    'API_KEY_REQUIRED': _message('WARNING', 'An API key is required for AI analysis.', 'Cần API key để phân tích AI.', 'Enter the key for this session; local DSP does not require it.', 'Nhập khóa cho phiên này; DSP cục bộ không cần khóa.'),
    'EQ_UNTRUSTED': _message('WARNING', 'There is insufficient reliable data for Auto EQ.', 'Chưa đủ dữ liệu đáng tin cậy để Auto EQ.', 'Remeasure a coherent passband; do not boost cancellation dips.', 'Đo lại dải thông có coherence tốt; không boost vùng triệt tiêu.'),
    'EQ_PREVIEW': _message('INFO', 'EQ results are a simulation only.', 'Kết quả EQ chỉ là mô phỏng.', 'No hardware DSP was changed. Verify the combined response and multiple microphone positions after manual adjustment.', 'Chưa thay đổi DSP phần cứng. Sau khi chỉnh thủ công, đo lại tổng và nhiều vị trí micro.'),
    'EXIT_ACTIVE': _message('WARNING', 'Stop measurement and exit?', 'Dừng phép đo và thoát?', 'The generator will be muted and the audio stream closed.', 'Bộ phát sẽ tắt tiếng và luồng âm thanh sẽ đóng.'),
    'EXIT_UNSAVED': _message('WARNING', 'Exit and discard unsaved trace changes?', 'Thoát và bỏ thay đổi đường đo chưa lưu?', 'Choose No to return and save the session first.', 'Chọn Không để quay lại và lưu phiên trước.'),
    'EXIT_ACTIVE_UNSAVED': _message('WARNING', 'Stop measurement, discard unsaved trace changes and exit?', 'Dừng đo, bỏ thay đổi đường đo chưa lưu và thoát?', 'Choose No to return and save first. Exiting mutes the generator.', 'Chọn Không để quay lại lưu trước. Khi thoát bộ phát sẽ tắt tiếng.'),
    'REPLACE_UNSAVED': _message('WARNING', 'Replace this session and discard unsaved trace changes?', 'Thay phiên này và bỏ thay đổi đường đo chưa lưu?', 'Choose No to keep the current session and save it first.', 'Chọn Không để giữ phiên hiện tại và lưu trước.'),
    'JOB_BUSY': _message('WARNING', 'A background operation is still running.', 'Một tác vụ nền vẫn đang chạy.', 'Wait for it to finish before starting another operation.', 'Chờ tác vụ hoàn tất trước khi bắt đầu thao tác khác.'),
    'INSTANCE_RUNNING': _message('WARNING','Another instance is already running.','Ứng dụng đang chạy ở cửa sổ khác.','Close the other instance before restarting.','Đóng cửa sổ đó trước khi mở lại.'),
    'SUPPORT_EXPORT_CONFIRM': _message('INFO','Save the support report shown below?','Lưu báo cáo hỗ trợ hiển thị bên dưới?','It contains version and OS information, audio counters and recent notification codes. No file contents, names or API key are included. The app saves locally and sends nothing.','Báo cáo gồm phiên bản, hệ điều hành, bộ đếm audio và mã thông báo gần đây. Không có nội dung tệp, tên tệp hay khóa API. Ứng dụng chỉ lưu cục bộ và không gửi dữ liệu.'),
    'SUPPORT_EXPORTED': _message('INFO','The support report was saved locally.','Đã lưu báo cáo hỗ trợ cục bộ.','Share it yourself if you want help investigating the issue.','Bạn có thể tự gửi tệp nếu cần hỗ trợ kiểm tra lỗi.'),
    'SUPPORT_EXPORT_FAILED': _message('ERROR','The support report could not be saved.','Không lưu được báo cáo hỗ trợ.','Choose a writable folder and try again.','Chọn thư mục có quyền ghi rồi thử lại.'),
    'RELEASE_PAGE_CONFIRM': _message('INFO','Open the project release page in your browser?','Mở trang phát hành dự án trong trình duyệt?','Review the version, release notes and package checks before installing.','Xem lại phiên bản, ghi chú và thông tin kiểm tra gói trước khi cài.'),
    'RELEASE_PAGE_FAILED': _message('WARNING','The release page could not be opened.','Không mở được trang phát hành.','Open the project release page from the README.','Mở trang phát hành dự án từ README.'),
    'UNHANDLED': _message('CRITICAL', 'An unexpected application error occurred.', 'Ứng dụng gặp lỗi ngoài dự kiến.', 'Review fault.log. Stop measurement safely and restart if the error persists.', 'Xem fault.log. Dừng đo an toàn và khởi động lại nếu lỗi tiếp diễn.'),
    'THREAD_FAILURE': _message('CRITICAL', 'A background thread failed unexpectedly.', 'Một luồng nền gặp lỗi ngoài dự kiến.', 'Review fault.log and restart the measurement after checking the interface.', 'Xem fault.log và đo lại sau khi kiểm tra thiết bị.'),
    'ROUTING_CHECK': _message('INFO', 'Routing was checked without changing compensation.', 'Đã kiểm tra đấu nối, chưa thay đổi bù trễ.', 'Positive delay means MIC arrives after REF; verify the physical input numbers.', 'Delay dương nghĩa là MIC đến sau REF; kiểm tra số ngõ vào vật lý.'),
    'DELAY_FOUND': _message('INFO', 'Measurement delay compensation was updated.', 'Đã cập nhật bù trễ phép đo.', 'Wait for fresh averages before capture.', 'Chờ dữ liệu trung bình mới trước khi lưu đường đo.'),
    'CAPTURE_LIMIT': _message('WARNING', 'The session already contains 200 traces.', 'Phiên đã có 200 đường đo.', 'Save the session and remove unused traces before another capture.', 'Lưu phiên và xóa đường đo không dùng trước khi lưu thêm.'),
    'NO_TRACE': _message('WARNING', 'No suitable measurement is selected.', 'Chưa chọn phép đo phù hợp.', 'Select a saved trace or wait for a valid live measurement.', 'Chọn đường đo đã lưu hoặc chờ phép đo trực tiếp hợp lệ.'),
    'CROSS_FAILED': _message('WARNING', 'Auto Cross could not complete this step.', 'Auto Cross chưa hoàn tất được bước này.', 'Confirm a common reference, microphone position, gain and reliable captures; restart the wizard if the reference changed.', 'Xác nhận cùng REF, vị trí micro, gain và đường đo tin cậy; làm lại nếu tham chiếu đổi.'),
    'CSV_PROVENANCE': _message('WARNING', 'Legacy CSV has no source provenance.', 'CSV cũ không có thông tin nguồn gốc.', 'Import a new export containing source metadata before mixing measurements for analysis.', 'Nhập bản xuất mới có metadata nguồn trước khi phối hợp các phép đo để phân tích.'),
    'NO_PHASE': _message('WARNING','A spatial magnitude average has no single measured phase.','Trung bình biên độ nhiều vị trí không có một pha đo duy nhất.','Use original single-position captures for delay, polarity, impulse and crossover analysis.','Dùng đường đo gốc tại từng vị trí để phân tích delay, cực tính, xung và phân tần.'),
    'MULTI_POSITION_CONFIRM': _message('WARNING','Average these microphone positions for EQ?','Trung bình các vị trí micro này để EQ?','Confirm the same loudspeaker, reference clock and gain, FFT size and microphone calibration. The result is magnitude-only.','Xác nhận cùng loa, clock tham chiếu, gain, cỡ FFT và hiệu chuẩn micro. Kết quả chỉ có biên độ.'),
    'CALIBRATION_INVALID': _message('ERROR','The microphone calibration file is invalid.','Tệp hiệu chuẩn micro không hợp lệ.','Use 2 or 3 numeric columns: positive ascending frequency, response dB, optional continuous phase degrees. Check the selected gain sign.','Dùng 2 hoặc 3 cột số: tần số dương tăng dần, đáp tuyến dB, pha liên tục tính bằng độ nếu có. Kiểm tra dấu gain đã chọn.'),
    'CALIBRATION_LOADED': _message('INFO','Microphone frequency-response correction is enabled for new TF data.','Đã bật hiệu chỉnh đáp tuyến micro cho dữ liệu hàm truyền mới.','No SPL calibration is implied. RMS/RTA stay raw dBFS; frequencies outside the file are masked. Existing captures are unchanged.','Đây không phải hiệu chuẩn SPL. RMS/RTA giữ dBFS thô; che tần số ngoài tệp. Đường đo đã lưu không đổi.'),
    'CALIBRATION_CLEARED': _message('INFO','Microphone correction was cleared for new measurements.','Đã bỏ hiệu chỉnh micro cho phép đo mới.','Existing calibrated captures retain their correction and provenance.','Đường đo đã lưu giữ nguyên hiệu chỉnh và nguồn gốc.'),
    'CALIBRATION_MISMATCH': _message('WARNING','The captures use different microphone calibrations.','Các đường đo dùng hiệu chuẩn micro khác nhau.','Use captures made with the same calibration before pair or crossover advice.','Dùng đường đo cùng hiệu chuẩn trước khi tư vấn căn cặp hoặc phân tần.'),
    'LOOPBACK_CONFIRM': _message('WARNING','Check relative electrical REF/MIC input-path delay?','Kiểm tra trễ tương đối hai đường vào điện REF/MIC?','Disconnect loudspeakers. Use line-level loopback into both inputs, phantom power off and safe gain. No playback is enabled automatically. This does not measure absolute interface roundtrip.','Ngắt loa. Nối loopback mức line vào hai ngõ vào, tắt phantom và đặt gain an toàn. Không tự bật phát. Đây không phải phép đo độ trễ vòng tuyệt đối của interface.'),
    'LOOPBACK_UNRELIABLE': _message('WARNING','Electrical loopback data are not reliable enough.','Dữ liệu loopback điện chưa đủ tin cậy.','Check line routing, clipping and continuous broadband excitation; compensation was not changed.','Kiểm tra đấu nối line, clipping và tín hiệu dải rộng liên tục; chưa đổi bù trễ.'),
    'LOOPBACK_RESULT': _message('INFO','The report shows relative input-path delay and gain.','Báo cáo hiển thị trễ và gain tương đối giữa hai đường vào.','Driver latency is reported metadata, not a measured DAC-to-ADC roundtrip. Confirm results with physical hardware.','Latency driver là metadata được báo, không phải trễ vòng DAC–ADC đã đo. Xác nhận bằng phần cứng thật.'),
}


def message_text(code, language='vi'):
    return MESSAGE_TEXTS[code]['en' if language == 'en' else 'vi']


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
        for key in ('CURSOR','Max RMS','Mic TF calibration'):
            source=key if self.vi else TRANSLATIONS[key]
            dest=TRANSLATIONS[key] if self.vi else key
            if text.startswith(source+' ') or text.startswith(source+':'): return dest+text[len(source):]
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
        if hasattr(self.window,'refresh_notification'): self.window.refresh_notification()
