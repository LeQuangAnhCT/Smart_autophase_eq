# Phát triển và kiểm thử

| Đường dẫn | Trách nhiệm |
|---|---|
| `main.py` | Điểm chạy tương thích cho batch, PyInstaller và `from main import Window` |
| `smart_autophase/core/` | DSP, validation, calibration, storage/CSV và xử lý dữ liệu đồ thị |
| `smart_autophase/advisor/` | System Advisor, phân tích crossover và truy vấn AI tùy chọn |
| `smart_autophase/ui/` | Cửa sổ Qt, Auto Cross wizard, theme, thông báo và Việt/Anh |
| `smart_autophase/windows/` | Nhận diện thiết bị, Driver Manager và `drivers.ps1` |
| `smart_autophase/audio/` | Facade AudioEngine, stream PortAudio, worker DSP và ring buffer |
| `audio.py` | Facade tương thích cho AudioEngine, pink_noise và sd |
| `tests/` | Characterization, fixture tổng hợp, kiểm thử Qt và benchmark |

Import mới dùng namespace `smart_autophase`. UI lấy `AudioEngine` và `sd` qua `smart_autophase.audio`. Phụ thuộc của core và thuật toán advisor không cần mở Qt hay PortAudio. Khi đổi import trong test, patch module sở hữu đường gọi. Không sao chép module dưới hai tên rồi nạp cả hai.

Chạy trong thư mục repo với Python 3.12 và các gói trong `requirements.txt`:

```powershell
.\.venv\Scripts\python.exe tests\run_tests.py
.\.venv\Scripts\python.exe tests\bench_performance.py --check
.\.venv\Scripts\python.exe -m smart_autophase --safe-audio
```

Test runner giả lập stream và chặn truy cập mạng hoặc subprocess Driver Manager. Benchmark Windows dùng callback giả lập và vẽ Qt offscreen. Xem [ghi chú Giai đoạn 4](../tests/STAGE4_NOTES.txt) để biết cấu hình tải và ngân sách.

Để chạy lại phép so sánh ở Giai đoạn 4 với các snapshot trước khi di chuyển module, dùng bản `tests/bench_performance.py` trong `artifacts/stage5-baseline.zip`. Bản script trong package hiện tại dùng các đường dẫn import mới.

Workflow [Windows](../.github/workflows/windows.yml) dùng `tools/build_windows.py` để đóng gói `main.py` bằng PyInstaller, gom PortAudio và đưa `drivers.ps1` vào thư mục cạnh module Driver Manager. Inno Setup tạo bộ cài sau khi bản frozen qua Demo smoke. Workflow còn chạy thử cài và gỡ trên runner Windows. Xem [quy trình phát hành](release.md) để chạy build thủ công và lập bằng chứng duyệt.

Bộ test chưa đo trên interface vật lý, kiểm thử soak ASIO/WASAPI hay hiệu chuẩn với máy phân tích tham chiếu. Giữ review phần cứng tách khỏi kết quả test tổng hợp.
