# Chất lượng và phạm vi

Snapshot Doris có 913.987 sự kiện, 122 tệp nguồn, 112 phiên được giữ theo V2 gồm 86 development và 26 test lịch sử. Đã giữ riêng mọi nhóm test, kể cả các tệp liên kết được khôi phục ở V1. Các thống kê số liệu lịch sử đọc từ CSV đã lưu.

Tổng số giây nằm giữa hai quan sát và thiếu bản ghi trên 122 tệp là 363,823. Khoảng thiếu dài nhất 964 giây. Chi tiết từng phiên trong timestamp_gap_analysis.csv. Chuỗi ngắn có thể giống nhau một cách tự nhiên. Cửa sổ 5 giây trước đây có 24 cửa sổ test khớp chuỗi byte, 10 giây có 1, từ 15 giây trở lên có 0. Số đo thời gian thu không xác nhận danh tính người dùng.

Mức nhị phân lịch sử là 1.113/1.114. RF chạy lại 2.314/2.316. RF 7 lớp trước đây đạt 0.985765 accuracy, 0.965501 Macro F1, trung bình CV 0.926682, train 0.998050. Mẫu số độ phủ là 2.203 với 1.124 đủ điều kiện. Dữ liệu lịch sử thiếu manifest của lần đo 99,91% đầu tiên.

