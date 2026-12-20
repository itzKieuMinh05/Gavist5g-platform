# Nhận diện ứng dụng chưa thấy

Lần lượt giữ lại mỗi ứng dụng làm unknown. Loại khỏi train và calibration mọi nhóm chứa ứng dụng này. Trong các nhóm huấn luyện, loại tiếp ứng dụng proxy để ước lượng ngưỡng theo F1 unknown. Một phần nhóm calibration dành cho isotonic, phần còn lại dùng chọn ngưỡng. Mô hình cuối học lại với toàn bộ nhãn đã biết. Mỗi ứng dụng xuất hiện 4 lần đánh giá theo fold. Điểm tổng hợp lấy trung bình ngang hàng qua bảy ứng dụng bị giữ lại.

| model         |   known_macro_f1 |   unknown_precision |   unknown_recall |   unknown_f1 |   false_acceptance |   false_rejection |   auroc |   coverage |   batch_ms_per_window |
|:--------------|-----------------:|--------------------:|-----------------:|-------------:|-------------------:|------------------:|--------:|-----------:|----------------------:|
| HDBSCAN       |           0.1413 |              0.1559 |           0.9941 |       0.2523 |             0.0059 |            0.8728 |  0.5659 |     0.1134 |                0.0673 |
| Hybrid        |           0.7441 |              0.2408 |           0.6512 |       0.3185 |             0.3488 |            0.3436 |  0.7992 |     0.6081 |                0.0723 |
| RF            |           0.7415 |              0.2404 |           0.6530 |       0.3176 |             0.3470 |            0.3488 |  0.7967 |     0.6023 |                0.0050 |
| calibrated_RF |           0.6937 |              0.2272 |           0.6571 |       0.3064 |             0.3429 |            0.3912 |  0.7569 |     0.5751 |                0.0050 |

Proxy có thể ít mẫu trong một fold. Ngưỡng có thể kém ổn định và không đại diện mọi ứng dụng tương lai. Thời gian trong bảng là chi phí dự đoán theo lô của RF hoặc cụm, chưa gồm chi phí fit và hiệu chỉnh. HDBSCAN thường từ chối cả lớp quen thuộc. Noise ở đây là tín hiệu từ chối gán lớp, chưa có nhãn sự cố mạng. Chưa chọn mô hình open-set để tích hợp.
