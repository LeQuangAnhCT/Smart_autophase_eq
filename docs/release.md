# Chuẩn bị phát hành Smart AutoPhase EQ

## Bản QA và phiên bản

`smart_autophase/version.py` là nguồn số phiên bản. Cửa sổ, log khởi động, báo cáo hỗ trợ và bộ cài đều lấy giá trị này. Trước khi phát hành bản mới, cập nhật phiên bản và CHANGELOG cùng nhau. Ghi lại commit, SHA-256, phiên bản Python, phiên bản wheel và danh mục DLL của đúng gói đã kiểm thử.

```powershell
.\.venv\Scripts\python.exe main.py --version
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe tools\build_windows.py --output-dir installer-output\qa
```

Có thể truyền `--iscc` nếu Inno Setup nằm ngoài thư mục mặc định. Build tạo EXE QA chưa ký, file SHA-256 và `qa-release.json`. Quy trình chạy Demo offscreen trên đúng bản PyInstaller trước khi biên dịch bộ cài. Trong bundle có LICENSE, THIRD_PARTY_NOTICES và `runtime-versions.json` với phiên bản wheel, đường dẫn license và tên file native. Version trong NPZ là schema dữ liệu riêng.

CI chạy Ruff kiểm lỗi cú pháp và tên biến, mypy với core và Bandit trên mã ứng dụng/build. Windows runner build, cài vào thư mục tạm, mở Demo và gỡ. Chỉ đính kèm file QA khi có yêu cầu kiểm thử được chủ dự án cho phép: chọn attach_qa_installer khi chạy workflow thủ công hoặc thêm [qa-installer] vào thông điệp commit trên main. Artifact không phải bản phát hành thương mại và có thể được người có quyền xem workflow tải xuống. Phát hành ra bên ngoài là bước riêng sau cổng duyệt.

## License và gói phụ thuộc

Mã ứng dụng dùng giấy phép thương mại độc quyền theo lựa chọn của chủ dự án. LICENSE xác lập thông báo bản quyền. Điều khoản cụ thể cho khách hàng phải được duyệt trong EULA. Xác minh chủ thể nắm quyền phát hành trước khi ký hợp đồng.

**Qt Community Edition.** Rà soát từng thư viện, plugin và phụ thuộc đi kèm trong bản build. PyInstaller onedir đặt DLL/extension cạnh app, nhưng bố cục đó chỉ là một phần của việc tuân thủ LGPL. Với thành phần dùng LGPL, cung cấp thông báo, toàn văn giấy phép và mã nguồn tương ứng của đúng bản phân phối, gồm mọi sửa đổi và công cụ/hướng dẫn cần thiết. Xác nhận người dùng có thể thay thư viện tương thích và chạy bản đã thay. Thành phần Python bị đóng gói vào PYZ cũng cần một cách thay hoặc relink phù hợp. Thử quy trình thay thư viện trong máy sạch và giữ bằng chứng. Điều khoản ứng dụng cần giữ quyền sửa/thay và reverse engineering để gỡ lỗi thay đổi thư viện theo LGPL. Rà riêng các phần chỉ có GPL hoặc có điều khoản bên thứ ba khác. Build loại DLL/plugin Qt Virtual Keyboard không dùng. Nguồn tham khảo: [nghĩa vụ Qt LGPL/GPL](https://www.qt.io/development/open-source-lgpl-obligations), [Qt Virtual Keyboard](https://doc.qt.io/qt-6/qtvirtualkeyboard-index.html).

**Qt thương mại.** Nếu không triển khai được quy trình thay thư viện hoặc hồ sơ LGPL của gói, xem phương án giấy phép Qt thương mại và dùng đúng bộ Qt/PySide6 thương mại từ Qt Account. Đổi LICENSE của app không đổi điều khoản của Community wheel. Vẫn rà các thành phần bên thứ ba đi kèm Qt. [Hướng dẫn Qt for Python thương mại](https://doc.qt.io/qtforpython-6/commercial/index.html)

**ASIO/PortAudio.** Bản QA có DLL PortAudio hỗ trợ ASIO. Safe Audio chỉ thay đổi backend khi chạy. Trước khi phân phối sản phẩm độc quyền, xác minh quyền dùng và phân phối đúng binary với Steinberg và hồ sơ của nhà cung cấp. Nếu chưa có quyền phù hợp, tách gói thương mại không chứa DLL ASIO và kiểm thử lại toàn bộ trên WASAPI. [ASIO SDK proprietary licensing FAQ của Steinberg](https://forums.steinberg.net/t/asio-sdk-proprietary-licensing-faq/1044024)

`THIRD_PARTY_NOTICES` và license thực tế từ wheel được đóng gói để rà. Giữ hồ sơ license từng thành phần native, kể cả PortAudio, thư viện toán học và Qt plugins. Tập hợp đủ notice/source tương ứng theo từng điều khoản trước khi duyệt. [Ngoại lệ phân phối của PyInstaller](https://pyinstaller.org/en/stable/license.html)

## Log, hỗ trợ và dữ liệu AI

- Audio log nằm trong thư mục dữ liệu cục bộ Qt, xoay ở khoảng 1 MiB và giữ hai bản cũ. Fault log ghi lỗi/stack cục bộ, được chuyển sang bản cũ khi vượt 1 MiB vào lần mở app tiếp theo. Phiên bản và chế độ Safe Audio được ghi lúc khởi động. Khóa API bị che ở đường log chuẩn.
- **Trợ giúp → Xuất báo cáo hỗ trợ** hiển thị JSON trước khi lưu. Báo cáo gồm phiên bản, nền tảng, trạng thái đo, lý do dừng gần nhất, bộ đếm audio và mã thông báo gần đây. Bộ đếm cuối phiên vẫn có sau khi Stop. Không có nội dung log, tệp đo, đường dẫn hay khóa API. Người dùng chọn có lưu và có chia sẻ tệp hay không. Cần đọc lại log thô nếu muốn tự chia sẻ vì log có thể chứa chi tiết môi trường.
- Tab AI độc lập với báo cáo hỗ trợ. App yêu cầu xác nhận từng lần trước khi gửi các điểm đo đã lấy mẫu, tên/role trace và phân tích DSP tới Chat Completions. Không gửi raw audio. Người dùng cần có quyền chia sẻ dữ liệu đo. Rà chính sách quyền riêng tư, nơi nhận dữ liệu, mục đích, quyền truy cập, thời gian lưu và cơ chế xóa dữ liệu theo tài khoản/khu vực thực tế. [OpenAI API Data Controls](https://developers.openai.com/api/docs/guides/your-data)

## Cổng phát hành

| Cổng | Bằng chứng cần có |
|---|---|
| Build sạch | CI xanh. Ghim bộ wheel sử dụng cho bản phát hành, lưu manifest, danh mục native và SHA-256. |
| Cài và cập nhật | Cài mới trên Windows 10 và 11 x64. Thử nâng cấp từ v0.7.5, mở NPZ/CSV cũ, chạy Demo, gỡ và kiểm tra dữ liệu đo người dùng vẫn còn. |
| An toàn audio | Trên 2–3 interface thật, ghi model, firmware, driver, hệ điều hành, sample rate, buffer và routing. Kiểm tra Safe Audio, xác nhận ASIO mỗi phiên, generator khởi động tắt tiếng, Hold và cooldown. |
| Soak và lỗi driver | Tối thiểu 30 vòng Run/Stop và một giờ đo WASAPI/ASIO cho các tổ hợp được hỗ trợ. Kiểm tra input-only, duplex, rút thiết bị, mất mẫu và resume. Dừng đánh giá ngay nếu Windows restart. Ghi callback p99, gap, bộ nhớ và nguyên nhân từng lỗi có thể tái lập. |
| So sánh phép đo | Dùng cùng loa, vị trí mic, REF điện, gain, FFT/rate, delay và smoothing với REW hoặc Smaart. Lưu file kết quả loopback, biên độ, pha và coherence; chốt dung sai thực địa trước khi duyệt. Không suy ra roundtrip tuyệt đối từ hai ngõ vào. |
| Pháp lý và dữ liệu | Phê duyệt EULA, privacy notice Việt/Anh, quyền thử/phân phối và các license Qt, ASIO, thư viện native của đúng gói. Xác lập quy trình nhận/xóa báo cáo hỗ trợ. |
| Ký và phát hành | Dùng chứng thư code signing của chủ dự án, ký chương trình và bộ cài, đóng dấu thời gian theo CA. Xác minh Authenticode trên máy sạch rồi tính lại SHA-256 trên file đã ký. Lưu thông tin signer, version, hash và biên bản duyệt. |

## Cập nhật

Từ **Trợ giúp → Mở trang phát hành**, xác nhận để mở Releases trong trình duyệt. Ứng dụng không tự tải hoặc chạy bộ cài. Đọc ghi chú phát hành, đối chiếu chữ ký và SHA-256. Dừng đo, lưu phiên NPZ và đóng app trước khi chạy bộ cài đã duyệt. Sau cập nhật, thử Demo trong Safe Audio rồi mới đo thật. Giữ bộ cài đã ký trước đó và bản sao dữ liệu để có thể quay lại. Bản cũ có thể chưa đọc được file NPZ mới hơn.

Bản QA dùng để kiểm chứng. Kết quả offscreen và phép đo tổng hợp chưa thay thế cho kiểm định trên interface thật, ký số, rà soát pháp lý hoặc phê duyệt phát hành.
