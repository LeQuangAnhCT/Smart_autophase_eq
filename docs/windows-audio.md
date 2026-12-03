# Âm thanh và driver trên Windows

## Safe Audio và ASIO

Shortcut cài đặt mặc định dùng `--safe-audio`, ẩn thiết bị ASIO trong danh sách. Shortcut **Smart AutoPhase EQ (ASIO)** dùng chế độ có ASIO. ASIO cần xác nhận một lần mỗi phiên. Demo không mở stream phần cứng.

Nếu Windows từng tự restart khi Run/Stop, dùng Demo hoặc Safe Audio trong khi kiểm tra driver chính hãng, Event Viewer, Reliability Monitor hoặc minidump. Sau Stop có cooldown 3 giây. Nếu một lệnh đóng driver lỗi, có thể thử Run lại sau cooldown khi lệnh native đã trả về. Ba lần đóng lỗi liên tiếp sẽ khóa Run và hướng dẫn cắm lại USB hoặc khởi động lại app. Nếu endpoint hotplug không xuất hiện sau Refresh, khởi động lại ứng dụng để nạp danh sách thiết bị.

## REF, MIC và generator

- Nối REF vào nguồn tham chiếu mức line phù hợp, MIC vào ngõ microphone qua preamp. Không nối đầu ra công suất loa trực tiếp vào interface. Kiểm tra phantom power theo loại thiết bị, đặc biệt trên đường loopback điện.
- Chọn ngõ ra tương thích cùng host API, hoặc chọn **Input only (external generator)**. WASAPI shared có thể dùng endpoint input/output riêng. ASIO duplex yêu cầu cùng thiết bị. Nếu driver từ chối duplex hay sample rate, thử chế độ input-only và nguồn phát ngoài.
- Có thể dùng preset IN 1 MIC / IN 2 REF / OUT 1 loopback / OUT 2 speaker. Kiểm tra dây thật trước khi xác nhận. Chế độ paired gửi cùng tín hiệu đến cặp ngõ ra. Chọn speaker-only nếu không dùng ngõ paired.
- Run khởi động generator ở trạng thái tắt tiếng. Giảm mức ampli/loa trước khi bấm On. Mức −10 dBFS trong ứng dụng là giới hạn peak số của generator. Hold và Stop tắt generator. REF vẫn đo tín hiệu vào đã chọn.
- Lỗi của một khối đo làm reset averaging và không làm mute đầu ra. Stop yêu cầu giảm gain trong khoảng 30 ms, đợi callback tới 300 ms và thử đóng stream bằng lệnh stop. Nếu thiết bị đã mất callback, app ghi timeout và tiếp tục đóng. Báo cáo hỗ trợ có mã dừng và bộ đếm audio.

## Driver Manager

Inventory đọc thông tin PnP, phiên bản/chữ ký driver và registry ASIO 64-bit. Scan dùng Windows Update Agent để lọc các bản cập nhật driver lớp MEDIA cho thiết bị đang kết nối. Download chỉ đưa gói vào cache WUA nếu điều khoản đã được chấp nhận. Cài đặt qua Windows Update hoặc dùng bộ cài ký số của hãng đúng model nếu driver ASIO không có trên WUA.

Chạy tác vụ driver khi đã dừng phép đo. Nếu policy của máy chặn tác vụ, dùng Windows Update hoặc Device Manager. Log xoay vòng `audio.log` và `fault.log` nằm dưới thư mục dữ liệu cục bộ của ứng dụng.
