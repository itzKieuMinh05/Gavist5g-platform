# Quan sát lũy tiến

Mỗi mẫu có chung mốc bắt đầu theo 60 giây. Các mô hình chỉ nhìn tiền tố 10, 30 hoặc 60 giây. Nhị phân sơ bộ ở 10 giây, 7 lớp ở 30 giây khi xác suất đúng hiệu chỉnh đạt 0,90, còn lại đợi 60 giây. Dùng một fold riêng để fit isotonic và hai fold còn lại để huấn luyện trước fold đánh giá. Tất cả chiến lược dùng chung 8.165 mốc có quan sát trong 60 giây. Ghi nhận từ chối nếu tiền tố rỗng. Mốc đầu tiên gồm cả nhãn nhị phân. Revision tính trên nhãn nhóm ban đầu được phát. So sánh này có cách lấy cửa sổ khác lưới cửa sổ liên tiếp 10 hoặc 30 giây.

| strategy   |   windows |   coverage |   rejection |   correct_yield |   accuracy |   macro_f1 |   mean_observation_s |   p95_observation_s |   first_prediction_s |   revision_rate |   compute_ms |
|:-----------|----------:|-----------:|------------:|----------------:|-----------:|-----------:|---------------------:|--------------------:|---------------------:|----------------:|-------------:|
| adaptive   |      8165 |     1.0000 |      0.0000 |          0.8622 |     0.8622 |     0.8670 |              45.2480 |             60.0000 |              16.2327 |          0.0078 |       0.0147 |
| fixed10    |      8165 |     0.8676 |      0.1324 |          0.7047 |     0.8123 |     0.7390 |              10.0000 |             10.0000 |              10.0000 |          0.0000 |       0.0060 |
| fixed30    |      8165 |     0.9720 |      0.0280 |          0.8220 |     0.8458 |     0.8264 |              30.0000 |             30.0000 |              30.0000 |          0.0000 |       0.0078 |
| fixed60    |      8165 |     1.0000 |      0.0000 |          0.8585 |     0.8585 |     0.8636 |              60.0000 |             60.0000 |              60.0000 |          0.0000 |       0.0042 |

Lợi ích thời gian trung bình có thật trên tập này, p95 vẫn 60 giây. Mức tăng F1 nhỏ và chưa xác nhận độc lập. compute_ms là chi phí dự đoán theo lô phân bổ trên mẫu, chưa gồm công việc tạo đặc trưng.
