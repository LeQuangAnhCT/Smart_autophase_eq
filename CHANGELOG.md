# Lịch sử thay đổi

## v0.8.0 — bản QA, chưa phát hành

- Nhãn Safe Audio trên thanh công cụ. Menu Trợ giúp mở trang phát hành và cho xem trước báo cáo hỗ trợ trước khi lưu cục bộ.
- Đồng bộ phiên bản app, log, báo cáo và bộ cài. CI thêm Ruff, mypy, Bandit và luồng kiểm thử bộ cài. Có giấy phép dự án, thông báo phụ thuộc và cổng duyệt phát hành.

- Di chuyển mã vào package `smart_autophase`, giữ launcher và facade âm thanh cho các điểm gọi hiện có.
- Thêm benchmark offscreen và ngân sách hiệu suất. Callback dùng ring cấp phát sẵn, FFT chạy theo lô, UI tái sử dụng nội suy log.
- Bù delay phân số, coherence hiệu chỉnh và N_eff. Áp dụng weighting cho Auto EQ, hỗ trợ trung bình nhiều vị trí, hiệu chuẩn đáp tuyến mic và kiểm tra loopback tương đối.
- Bảo toàn nguồn trace qua CSV/NPZ, thêm xác thực đầu vào, thông báo song ngữ và xử lý lỗi có che bí mật. Thêm các bộ test characterization, lỗi và phép đo tổng hợp.

## v0.7.5

- Cải tiến đồ thị đo trực tiếp và trình bày các đường live.

## v0.7.2

- Tự chuẩn bị ngõ generator tương thích, paired mặc định khi có cặp phù hợp, hỗ trợ speaker-only/input-only và giữ khởi động im lặng.
- Lược bỏ checkbox bật generator và các điều khiển trùng lặp.

## v0.7.1

- Nút desktop phẳng và gọn, có trạng thái hover/focus/disabled/checked và biểu tượng transport.

## v0.7.0

- Theme charcoal thống nhất ở workspace đo, Config, báo cáo và Auto Cross.

## v0.6.9

- Auto Cross mở theo capture đã lưu, hỗ trợ kéo capture, nhập NPZ/CSV và ảnh tham chiếu. Cập nhật heuristic Find Delay.

## v0.6.8

- Auto Cross có hướng dẫn đo 2-way và 3-way, delay chung, kết quả theo cặp và PEQ cut-only preview.

## v0.6.7

- Giảm tải khi phát pink noise liên tục, yêu cầu latency 250 ms cho WASAPI output và thêm kiểm thử buffer thay đổi kích thước.

## v0.6.6

- Giảm chi phí callback, điều chỉnh latency WASAPI duplex, bỏ repaint sau khi đường vẽ ổn định và hạ nhịp vẽ khi phát hiện underrun.

## v0.6.5

- Giao diện Việt/Anh, Config âm thanh gọn và chuyển tiếp giữa các khung vẽ trực tiếp.

## v0.6.4

- Clarity điều khiển mức hiển thị các đoạn coherence thấp ở magnitude/phase.

## v0.6.3

- RTA RMS băng hẹp và octave, spectrograph trực tiếp 60 giây, preset định tuyến và thao tác hàng loạt trong thanh dữ liệu.

## v0.6.2

- Safe Audio, xác nhận ASIO theo phiên, engine dùng một lần và cooldown khi Stop.
- Driver Manager, tự gợi ý interface và cặp output, pink noise WASAPI/ASIO, log luân phiên.
- Workspace TF, input RMS, điều khiển delay, Track, kiểm tra routing, cảnh báo delay âm và nhận biết gián đoạn đầu vào.

## v0.3.0

- System Advisor theo role, dải overlap, gợi ý từng cặp, EQ preview, tình huống tổng hợp và phân tích AI tùy chọn.
