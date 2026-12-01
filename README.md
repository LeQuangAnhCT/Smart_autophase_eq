# Smart AutoPhase EQ v0.7.5 — preview
Ứng dụng đo âm thanh desktop độc lập, không chứa hoặc sử dụng mã/tài nguyên Smaart. Windows 10/11 x64. Python 3.12 + NumPy/SciPy (DSP native), Qt/PySide6, pyqtgraph, PortAudio qua sounddevice. Đây là lựa chọn cho MVP để dễ thử nghiệm; chưa phải engine C++ real-time hard deadline.

## Bộ cài Windows 10/11 x64
Tải file `SmartAutoPhaseEQ-0.7.5-x64-Setup.exe` tại [GitHub Releases](https://github.com/LeQuangAnhCT/Smart_autophase_eq/releases) sau khi workflow build thành công. Bộ cài chứa runtime Python, tạo shortcut Start Menu và tùy chọn Desktop, hỗ trợ gỡ cài đặt trong Settings. Bản preview chưa ký số; kiểm tra SHA256 trước khi dùng. Driver ASIO chính hãng vẫn cần cài riêng nếu thiết bị yêu cầu.

## Chạy trên Windows từ source
1. Cài Python 3.12 x64 chính thức: https://www.python.org/downloads/ (có Python Launcher `py`).
2. Giải nén source, chạy `setup_and_run.bat` (tạo môi trường riêng, cài dependency từ PyPI, chạy test, mở app). Lần sau dùng `run.bat`.
3. Chọn Demo để kiểm tra bằng tín hiệu giả lập nội bộ, không phát âm thanh ra loa; đợi vài giây rồi Find Delay (~12.5 ms cộng trễ bộ lọc), Capture và Auto EQ.
4. Đo thật: dùng sound card có ít nhất hai input chung clock, kết nối Reference với tín hiệu nguồn qua loopback điện mức line phù hợp; Mic nối measurement microphone qua preamp phù hợp. Không nối đầu ra công suất loa trực tiếp vào sound card. Dùng pink noise từ nguồn ngoài với mức an toàn, tắt/mute các loa không đo. Chọn host ASIO hoặc WASAPI, REF/MIC, 48 kHz, FFT 32768. Run, Find Delay, đợi coherence ổn định, Capture. Không chạy Smaart cùng lúc nếu ASIO độc quyền.
5. Auto EQ: chọn trace, dải tần và target dB tương đối với reference, không phải SPL. Cut-only PEQ, giới hạn mỗi filter -6 dB, mô phỏng biên độ/pha, không ghi vào DSP phần cứng. Align: Ctrl chọn hai capture ở cùng vị trí mic, cùng routing/reference/gain, nhập vùng crossover, Align 2 traces; đo lại đáp tuyến tổng để xác nhận.
6. Save/Open lưu trace NPZ; Export CSV xuất dữ liệu trace. Tên/màu trace có thể lưu (màu gán tự động). AI Analyze nhập API key và model hỗ trợ Chat Completions; xác nhận gửi dữ liệu đã lấy mẫu và tên trace tới OpenAI. Key chỉ trong RAM; phí API riêng. Không cần API để đo hoặc tối ưu cục bộ.

## Driver Manager
Để phát pink noise từ ứng dụng, chọn thiết bị ASIO, bật **Enable ASIO pink noise**, chọn **Noise output** rồi bấm **Run**. Luồng bắt đầu ở trạng thái im lặng. Bấm **Pink Noise** để phát hoặc tắt. Mức mặc định là −10 dBFS peak. Hạ mức trên ampli hoặc loa trước khi bật và tăng dần theo nhu cầu. REF vẫn lấy tín hiệu từ ngõ vào đã chọn, nên cần định tuyến loopback hoặc nối line output vào line input phù hợp nếu muốn đo transfer function.

Nếu nối **Output 1 → Input 1** làm tham chiếu và **Output 2 → loa**, chọn **Noise output 2** và bật **Also send to paired output (REF loopback)** trước khi bấm **Run**. Khi đó cả hai output nhận cùng tín hiệu.

- Refresh liệt kê thiết bị 2 input trở lên, host API và số kênh; ưu tiên ASIO, WASAPI. Inventory dùng PnP, driver provider/version/signature và registry ASIO 64-bit. Driver chưa nhận diện đúng class MEDIA có thể không xuất hiện.
- Drivers > Scan updates: Windows Update Agent quét driver áp dụng được, lọc class MEDIA và Hardware/Compatible ID của thiết bị đang kết nối. Chọn bản cập nhật để download tự động vào cache WUA. Không cài ngầm, không chấp nhận EULA thay người dùng, không tải từ site bên thứ ba. Dùng Windows Update Optional Updates để xem/cài. Có thể cần quyền admin hoặc policy cho phép WUA. Nếu PowerShell bị policy chặn, dùng Windows Update/Device Manager; không tắt policy.
- ASIO riêng của hãng có thể không có trên Windows Update. Tải installer ký số từ trang chính hãng đúng model. Không có cơ sở dữ liệu vendor đầy đủ trong v0.1.
- Không cập nhật driver khi đang đo. Nếu đang chạy tác vụ scan/download, hãy để hoàn thành trước khi bắt đầu phép đo. Sau khi cài driver, đóng/mở app hoặc restart Windows nếu cần.

## Giới hạn và kiểm thử
- DSP H1 transfer function, exponential spectral averaging, coherence và bù delay theo mẫu nguyên ±500 ms. **EQ / Phase** có làm mượt đồ thị theo phân số octave, đường target, xem trước PEQ và căn delay/polarity cho hai trace. Làm mượt chỉ ảnh hưởng hiển thị. RTA hiển thị mức FFT bin dBFS. Chưa có fractional delay, delay tracking, calibration. Impulse preview là IFFT của transfer function có giới hạn dải tần/coherence, không phải impulse thô đã hiệu chuẩn.
- Giao diện dùng timer 50 ms; live plot giới hạn 10 Hz, meter khoảng 6–7 Hz, impulse khoảng 2 Hz. Đường live chỉ vẽ lại khi có kết quả FFT mới, tốc độ phụ thuộc kích thước FFT và sample rate. Chưa benchmark FPS trên phần cứng thật.
- `python -m unittest discover -s tests -v` chạy test delay +/-600 samples, transfer gain/phase/coherence qua ring wrap, PEQ và pair alignment, lưu/mở.
- CI Windows chạy test và khởi tạo UI offscreen. Workflow build installer EXE chưa ký số và kiểm tra khởi chạy Demo, cài đặt/gỡ cài đặt trên Windows.

## Đưa source lên GitHub
Tạo commit trong thư mục chứa README (không thêm Smaart archive/API key):
```bash
git init -b main
git add .
git commit -m "Initial Smart AutoPhase EQ v0.1"
git remote add origin https://github.com/LeQuangAnhCT/Smart_autophase_eq.git
git push -u origin main
```
Nếu repo đã có commit, clone trước, sao chép source vào repo rồi commit/push; không force push.


## System Advisor v0.3.0
- Gán role trước khi Capture hoặc Set role on selected: Full/Main, Sub, Low, Mid, High, Monitor, Fill, Delay speaker, Other. Role lưu trong NPZ, mở được NPZ cũ.
- Tab System: chọn môi trường, nhập Low/High và Target dB ở EQ / Phase; Ctrl-select 1–8 trace. Chỉ xác nhận cùng mic/reference/clock/gain nếu thực sự đúng. Với nhiều trace, báo cáo từng cặp; không phải nghiệm delay toàn hệ thống. Vùng overlap tự tìm theo mức tương đối và coherence. Phase overlay dùng common reference, không so sánh tùy tiện phase đã compensate độc lập.
- Màu xanh/vàng/đỏ cho vùng phase của cặp tin cậy đầu tiên; mag vàng đỉnh, tím dip không boost, xám coherence thấp. EQ preview cho trace đầu tiên, giới hạn cut/Q theo môi trường; target tương đối, không phải SPL. Không tự thay đổi DSP phần cứng. Đo lại tổng và nhiều vị trí.
- Load synthetic case: 13 tình huống tạo từ mô hình lọc, delay, polarity, phản xạ và coherence giả lập; dữ liệu có nhãn SYNTH, không phải đo thực địa. Có thể Save NPZ và Export CSV. Không trộn synthetic với đo thật.
- AI tab gửi dữ liệu đo đã lấy mẫu, vai trò, môi trường và báo cáo DSP khi có API key và xác nhận. Không tự gọi API. API không phải công cụ tính delay chính; các ngưỡng là heuristic cần hiệu chỉnh bằng đo thực.

## Stability v0.6.2
- Nếu Windows từng tự restart khi Run/Stop, ngừng thử ASIO trên máy thật cho tới khi kiểm tra driver chính hãng, Event Viewer / Reliability Monitor và minidump. WASAPI được ưu tiên mặc định; Demo không mở hardware stream. ASIO cần xác nhận một lần mỗi phiên. Không đảm bảo ngăn được lỗi kernel/driver.
- Audio engine single-use, shutdown idempotent, khóa Run/Stop/Refresh trong chuyển trạng thái, cooldown 3 giây, chặn mở lại sau lỗi shutdown, không gọi private PortAudio terminate/initialize. Refresh chỉ liệt kê thiết bị hiện có; khởi động lại app nếu hotplug không nhận.
- Log xoay vòng audio.log và fault.log trong thư mục AppLocalDataLocation. Không ghi API key. Single instance hạn chế xung đột thiết bị. Kiểm thử CI dùng Demo và mock, không stress test ASIO thật.
- TF workspace: impulse ước lượng phía trên, phase và magnitude nền đen, coherence trục phải độc lập, spectrum và all plots riêng. Không sao chép tài nguyên Smaart.

- Bộ cài mặc định mở Safe audio (`--safe-audio`, bỏ ASIO); shortcut Start Menu **Smart AutoPhase EQ (ASIO)** mở chế độ ASIO riêng. Nếu từng reset máy, không dùng shortcut ASIO trước khi xác định nguyên nhân. Smoke test EXE không bật ASIO.

## Control strip v0.6.2
- Right strip: Real Time / Impulse, actual input sample peak and peak hold, TF engine REF/MIC RMS mini meters, Run/Stop/Hold, averaging depth, Find/Set and ±0.1 ms measurement delay, Pink Noise. SPL remains disabled (no acoustic calibration).
- Settings gear opens persistent dialog for hardware, EQ/Phase, System, AI and Report. + TF Engine configures the single available engine; simultaneous engines are not implemented. Hold freezes display, mutes internal generator and blocks capture. Track is optional and only applies stable high-correlation changes within 5 ms; use Find for larger changes. Safe Audio and cooldown retained.

## Generator v0.6.2
WASAPI shared-mode and ASIO output: choose an input under Config and a compatible playback endpoint in Signal Generator, select channel, enable generator before Run. WASAPI defaults to armed but always starts muted; ASIO defaults to unarmed. On/Off changes gain only, does not reopen devices. If duplex is unsupported or sample rates differ, disable generator for input-only measurement; use an external generator. Physical line loopback and compatible common-clock inputs are required for valid TF; selecting an output does not create a digital reference. Input FFT windows below -75 dBFS RMS on either channel are suppressed; this is a conservative fixed heuristic, not SPL calibration. Red coherence display is smoothed only for readability. Hardware WASAPI/ASIO must still be validated on the actual interface.

## Auto device detection v0.6.2
Automatically ranks installed two-channel USB/pro audio interfaces, prefers WASAPI in Safe Audio, pairs same-interface playback endpoints by name/host, and leaves unmatched output unselected instead of guessing laptop speakers. Manual selection is retained while present. Polls the existing PortAudio endpoint list every 5 seconds while idle and handles Windows device-change notification; PortAudio can cache endpoints, so hotplug may require restarting the app. Does not install drivers or start streams automatically. Windows must expose the device first. Ambiguous same-brand devices may require manual output selection.

## Measurement reliability v0.6.2
- Distinguish input discontinuities, output underruns and worker queue gaps. A real input gap invalidates spectral averages, but does not discard subsequent continuous blocks. Output underrun counts are diagnostic rather than automatically clearing the captured REF/MIC. No automatic driver reopen.
- Fixed sample-hop FFT (50% overlap), minimum averaging depth 4; actual H1 cross-spectrum, phase smoothing default Off and magnitude 1/12 octave. A quiet input invalidates TF but RTA remains visible. Capture snapshots current coherent trace before dialog.
- Test known filter response, delay, polarity, sample rates, variable callback sizes and uncorrelated channels. These are synthetic/driver mock tests, not calibration against Smaart or physical interface. Use the same hardware, physical REF loopback, native sample rate, input routing, measurement delay and smoothing to compare. Do not use automatic EQ until physical verification passes.

## Routing verification v0.6.2
REF is the electrical reference and MIC the measurement. Config offers Swap REF/MIC (idle only) and Check routing/delay (live, non-mutating). Positive raw delay means the measurement arrives later than REF. Find warns without applying a negative delay below -0.2 ms; signed compensation remains possible manually for intentional reference latency. Impulse label distinguishes compensation and estimated residual peak. Automatic analysis after capture/stop is off by default while validating measurements. No automatic channel reversal or equalization to match Smaart. Verify via physical loopback at matched input gain and sample rate, then compare a measured loudspeaker with matched routing, compensation and smoothing.

## v0.6.2
RMS input meter (400 ms exponential power average), max RMS, 350 ms optional display smoothing (circular for phase; invalid points disappear immediately), octave ticks, fixed graph ranges, 1/6 octave display defaults, magnitude ±18 dB and zoom controls. Raw DSP/capture data remain independent. Default REF 2 / MIC 1 / OUT 2 for the user's wiring; paired output must be explicitly enabled for loopback. Generator still uses peak-referenced gain as a safety limit, not a peak input measurement. Sample peaks are only inspected to detect clipping. Not a full Smaart Suite equivalent: MTW, simultaneous multi-engine acquisition, spectrograph, calibrated SPL/Leq, advanced IR and hardware verification remain outstanding.

## v0.6.3
Spectrum RMS display with narrowband and 1, 1/3, 1/6, 1/12, 1/24 octave modes. Convert legacy Hann coherent-amplitude FFT bins into energy-normalized RMS power before summing. Spectrum display is uncalibrated dBFS, not SPL; synthetic saved traces do not represent real FFT spectra. Live spectrograph: 60 seconds, 0.5 s display samples, 384 log-frequency columns, fixed -100 to -20 dBFS RMS/bin range. Blank rows indicate no fresh frame. This is display history of the existing MIC spectrum, not a high-resolution IR spectrogram. Stored TF data and legacy CSV bin levels remain unchanged.

Config wiring preset explicitly confirms IN 1 MIC / IN 2 REF / OUT 1 loopback / OUT 2 speaker; it resets the generator to -10 dBFS peak and does not start playback. Data bar includes show/hide all and selection actions.

## v0.6.4 Clarity
Display-only slider 0–100 (default 75). At minimum, only bins at or above Min. coherence are shown. At maximum, finite nonzero-coherence bins below that threshold appear dim in Phase and Magnitude. Missing/zero-coherence bins and phase wraps remain gaps. Frequency smoothing remains independent, with a denser log display grid. No change to raw TF, saved traces, EQ/phase analysis or RMS. Low-coherence cursor readings are labeled. Lowering the display mask does not make data more reliable.


## v0.6.5
Giao diện tiếng Việt/Anh, cấu hình âm thanh gọn, nhiễu hồng mặc định -10 dBFS peak (khởi động tắt tiếng), render mục tiêu 60 Hz với chuyển tiếp chỉ dành cho hiển thị. Chưa xác nhận FPS hoặc độ chính xác trên thiết bị thật.


## v0.6.6
Reduce audio callback overhead, request 150 ms WASAPI duplex latency, skip settled plot repaints and temporarily reduce display refresh to 30 Hz after output underruns. Real interface playback still requires verification.


## v0.6.7
Optimize steady-state pink noise rendering, request 250 ms WASAPI output latency, log callback timing and underrun diagnostics, add variable-block continuous generator regression test. Physical hardware verification still required.


## v0.6.8 Auto Cross
Guided 2-Way FULL/SUB and 3-Way LOW/MID/HIGH live captures with common delay, per-speaker fresh averaging, offline crossover candidates, pairwise alignment advice and cut-only PEQ previews. RCF model names are editable identification metadata, not verified manufacturer presets. Stop audio before analysis. No DSP control or AI network dependency. Pairwise three-way delays are not a joint solution. Verify all recommendations on actual hardware.


## v0.6.9
Auto Cross opens in saved capture mode. Drag a single capture, import NPZ/CSV, or attach screenshot for visual reference only. No image digitization, TRF parser or screenshot-derived delay/EQ. Confirm common measurement setup. Includes revised Find Delay heuristic from preceding commits.


## v0.7.0
Neutral charcoal workstation theme across main measurement, configuration, reports and Auto Cross. Simplified toolbar; no DSP changes in this release. Windows visual verification pending.


## v0.7.1
Compact flat desktop buttons, distinct hover/focus/disabled/checked states and media transport icons. No measurement algorithm changes.


## v0.7.2
Remove generator permission checkboxes and redundant View, Timer, Analysis/Report sidebar buttons. Matched WASAPI/ASIO output is prepared automatically; generator starts muted. Paired speaker + REF output is the default when the adjacent pair exists. Speaker-only routing and explicit input-only mode remain available. Check physical wiring and lower loudspeaker gain before turning noise on.
