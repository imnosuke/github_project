# Snapshot RepoScope đến 28/11/2026 UTC

Snapshot bao phủ 697 ngày từ 01/01/2025 đến 28/11/2026 UTC cho 20 repo đã đăng ký. Có 694 ngày đủ 24/24 tệp giờ, 423 ngày `complete` và 274 ngày `provisional`.

Hai ngày mới được xuất từ ClickHouse Gold bằng APP-02. Cả hai có đủ 24 tệp giờ. Ngày 27/11 được bổ sung trạng thái đóng chưa merge của pytorch/pytorch#206233 từ GitHub Pull Requests API. Giờ đóng trên GitHub là 09:38:34 UTC, cách sự kiện đóng trong GH Archive 54 giây. Ngày 29/11 chưa đủ 24 giờ tại thời điểm xuất.

Demo ML dùng snapshot này cho đánh giá hồi cứu ML-03 chỉ dựa vào lượt star và cho dự báo Persistence của ML-04. Đánh giá dùng 30 mốc gần nhất đã đủ nhãn, với tập huấn luyện nằm trước cửa sổ đầu vào của holdout. Ridge trong đánh giá này dùng một đặc trưng là tổng lượt star 30 ngày. Bộ holdout đã khóa và batch đối chiếu lịch sử vẫn truy cập được trong Demo ML.
