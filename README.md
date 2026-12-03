# Smart AutoPhase EQ

Ứng dụng đo âm thanh hai kênh REF/MIC cho Windows 10/11 x64. Dùng Python 3.12, NumPy/SciPy, PySide6, pyqtgraph và PortAudio qua sounddevice. Giao diện tiếng Việt và tiếng Anh. Phiên bản hiện tại là v1.0.0, ứng viên QA chưa được duyệt phát hành.

Ứng dụng có hàm truyền H1, coherence, delay phân số, RTA/spectrograph, Auto EQ cut-only, Align và Auto Cross. Chế độ Demo dùng tín hiệu nội bộ và không phát ra loa. Tab AI là tùy chọn và yêu cầu xác nhận trước khi gửi dữ liệu.

## Chạy trên Windows

1. Cài [Python 3.12 x64](https://www.python.org/downloads/) kèm Python Launcher.
2. Chạy `setup_and_run.bat` để tạo môi trường, cài dependency, chạy test và mở ứng dụng. Những lần sau có thể dùng `run.bat`.
3. Chọn **Demo**, đợi coherence ổn định, rồi thử **Find Delay**, **Capture** và **Auto EQ**.

Mở từ source ở chế độ Safe Audio sau khi đã tạo môi trường:

```powershell
.\.venv\Scripts\python.exe main.py --safe-audio
```

Các bản được duyệt phân phối có thể tải ở [GitHub Releases](https://github.com/LeQuangAnhCT/Smart_autophase_eq/releases). Shortcut mặc định mở Safe Audio và app hiển thị nhãn chế độ trên thanh công cụ. Chế độ ASIO mở riêng và vẫn cần xác nhận trong ứng dụng.

## Tài liệu

- [Đo REF/MIC, đọc trace và kiểm chứng EQ](docs/measurement.md)
- [Định tuyến, Safe Audio và Driver Manager](docs/windows-audio.md)
- [Cấu trúc mã, lệnh kiểm thử và đóng gói](docs/development.md)
- [Giấy phép, báo cáo hỗ trợ, cập nhật và cổng phát hành](docs/release.md)
- [Lịch sử thay đổi](CHANGELOG.md)

DSP và giao diện đã được kiểm tra bằng tín hiệu tổng hợp, Demo và driver giả lập. Cần kiểm chứng trên interface thật trước khi dùng kết quả để chỉnh hệ thống. Ứng dụng hiển thị mức tương đối và dBFS. Chưa hỗ trợ SPL đã hiệu chuẩn, MTW hay đo đồng thời nhiều engine.
