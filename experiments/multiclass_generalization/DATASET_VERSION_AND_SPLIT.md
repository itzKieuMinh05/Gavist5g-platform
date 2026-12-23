# Phiên bản dữ liệu và khóa đánh giá

Nhánh feat/cold-8class-sota-swarm, mã nền a5fe906. Nguồn là 122 CSV của GAViST5G, có cả broadband và 5G. Từng SHA-256 khớp [manifest gốc](../results/split_manifest.csv). Dùng lại process_file để so từng hàng và từng cột với bản gzip 317.279 hàng, dung sai số thực 1e-7. [Khóa](lock.json) lưu SHA-256 dữ liệu, bộ dựng cửa sổ, audit và manifest. [Danh sách phiên](session_groups.csv) phân biệt group lịch sử với related mới.

| Phạm vi | Phiên | Nhóm liên quan | Sự kiện | Khoảng 30 s | Rỗng | Thưa | Hợp lệ |
|---|---:|---:|---:|---:|---:|---:|---:|
| Trước chia |122|96|913987|22818|873|8841|13104|
| Development |93|76|726811|17970|635|6872|10463|
| Test lịch sử mở rộng |29|20|187176|4848|238|1969|2641|

Giữ nguyên cả 122 phiên và nhãn nguồn. Mười phiên YouTube bị loại trong Phase 09 trở về cùng nhóm với Crave. Tập kiểm tra gồm 26 phiên test cũ cùng 3 phiên liên quan. Đây là dữ liệu lịch sử đã được dùng, không phải bằng chứng xác nhận độc lập. Mỗi nhóm chỉ thuộc một phía, kể cả ở vòng trong. Thuật toán không đảm bảo tách theo người dùng, nhà mạng, thiết bị hoặc tương lai.

[Manifest](split_manifest.csv) có outer 0–4 và inner0–inner4 cho từng vòng ngoài. Inner5 dùng khi refit toàn bộ development. Giá trị −1 loại khỏi phép chia tương ứng. Trong 76 nhóm development, lớp ít nhóm nhất là VAL với 6 nhóm nên dùng được 5 × 3. Mỗi lượt StratifiedGroupKFold nhận một dòng mỗi phiên. Audit thử trước 128 cách xáo theo dãy cố định 42–169, bỏ phân hoạch thiếu lớp rồi tối thiểu hóa tổng bình phương sai lệch tỷ phần phiên từng lớp khỏi 1/k. Chỉ dùng nhãn và nhóm development, không chấm mô hình hay đổi test. Seed outer 162, các seed inner nằm trong manifest. Seed học 42.

Khoảng ứng viên tính từ bin đầu tới bin cuối mỗi phiên, kể cả hai biên và khoảng trống giữa chúng. Bin bằng phần nguyên timestamp / độ rộng. Cần ít nhất 4, 10, 20 giây quan sát tương ứng 10, 30, 60 s. Không suy diễn thời lượng ngoài phần ghi được. [Chi tiết theo phiên](coverage_by_session.csv) và [theo lớp](coverage_metrics.csv).
