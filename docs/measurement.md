# Đo và đánh giá đáp tuyến

## Đo H1

Chọn một interface có hai ngõ vào chung clock. REF nhận tín hiệu điện tham chiếu, MIC nhận tín hiệu từ microphone đo qua preamp phù hợp. Kiểm tra định tuyến và mức an toàn trước khi phát tín hiệu. Xem [kết nối và generator](windows-audio.md).

Chọn các kênh và sample rate gốc của interface. Có thể bắt đầu với 48 kHz và FFT 32.768 nếu thiết bị hỗ trợ. Bấm Run, đợi vài FFT rồi Find Delay. Delay dương nghĩa là MIC đến sau REF. Find cảnh báo nếu MIC đến sớm hơn khoảng 0,2 ms. Config có kiểm tra routing khi đang đo và đổi REF/MIC khi đã dừng. Track tùy chọn chỉ áp dụng thay đổi nhỏ, ổn định và có tương quan cao. Dùng Find lại khi di chuyển mic hoặc đổi đường tín hiệu.

Capture sau khi coherence ổn định và ngõ vào còn headroom. Hold đóng băng hiển thị, tắt generator và chặn Capture. Gián đoạn đầu vào hoặc tràn ring làm mất hiệu lực lần đo liên tục hiện tại. Lỗi đầu ra được đếm riêng vì REF điện vẫn ghi tín hiệu đã phát.

Chọn **Mic TF calibration** để dùng file tùy chọn. Dùng cột tần số tăng dần và đáp tuyến dB, có thể thêm pha liên tục theo độ. Chọn file là đáp tuyến đo được hoặc gain hiệu chỉnh để ứng dụng dùng đúng dấu. Hiệu chỉnh chỉ áp dụng trong dải có dữ liệu của file và không thay đổi capture cũ. Electrical loopback check báo độ lệch tương đối giữa hai ngõ vào và latency do driver cung cấp. Để đo roundtrip tuyệt đối cần phép đo DAC→ADC độc lập.

## Đọc đồ thị và lưu trace

Coherence và SNR theo bin giúp nhận biết dải có dữ liệu tin cậy. **Min. coherence** đặt ngưỡng đường đậm. **Clarity** mở dần đường mờ dưới ngưỡng. Ở 100%, mọi bin hữu hạn có coherence dương đủ điều kiện hiển thị, tùy smoothing, điểm ngắt pha và lưới vẽ. Sàn công suất REF/MIC, coherence bằng 0 và NaN từ capture cũ vẫn có thể tạo khoảng trống.

Các điều khiển hiển thị không đổi tiêu chí chọn bin của EQ, Align, Capture hay Impulse Preview. Khi trace có thống kê SNR, phân tích vẫn giữ sàn 3,01 dB trước khi xét ngưỡng coherence riêng. Khi phát generator, đồ thị trực tiếp dùng lưới nhỏ hơn để giảm tải. RTA đọc dBFS RMS với tùy chọn băng octave. Spectrograph giữ lịch sử 60 giây của phổ MIC.

Save/Open dùng NPZ. Bản hiện tại đọc NPZ v1 và có thể ghi v2 khi cần giữ delay phân số hay metadata mới. CSV có thể giữ dấu nguồn đo và thông tin calibration. Capture từ mô hình tổng hợp có nhãn SYNTH. CSV cũ thiếu thông tin nguồn vẫn có thể xem nhưng có thể bị chặn ở các phép phân tích cần nguồn đo xác định.

## Auto EQ, Align và Auto Cross

- Auto EQ đề xuất PEQ cut-only và mô phỏng biên độ/pha. Target là mức tương đối. Chọn 2–8 capture tương thích nếu cần lấy trung bình nhiều vị trí cho EQ. Trace trung bình giữ biên độ và coherence nhưng không có pha dùng cho Align hay Auto Cross.
- Align so sánh hai capture cùng mic, vị trí, reference, clock và gain trong vùng crossover. Đo lại tổng sau khi áp dụng delay hoặc polarity.
- Gán role trước khi chạy System Advisor. Báo cáo nhiều trace phân tích từng cặp. Auto Cross hỗ trợ FULL/SUB và LOW/MID/HIGH từ capture đã lưu hoặc quy trình đo có hướng dẫn. Nhãn mẫu loa chỉ dùng để nhận diện. Ảnh đính kèm là tài liệu đối chiếu trực quan.
- AI dùng model có hỗ trợ Chat Completions và yêu cầu xác nhận nội dung gửi. Dữ liệu gửi có thể gồm các điểm đo đã lấy mẫu, tên/role trace và báo cáo DSP. API key chỉ dùng trong phiên và được che khỏi log. Đo, Align, Auto EQ và Auto Cross chạy cục bộ.

Để đối chiếu với REW/Smaart, dùng cùng interface, đường REF điện, vị trí mic, sample rate, gain, delay và chế độ smoothing. Kiểm tra loopback trước, sau đó so sánh một đáp tuyến loa và đo lại tổng sau hiệu chỉnh.
