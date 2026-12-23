# GAViST5G · Kiểm định phân loại COLD

**Chọn theo development ở 30 giây.** CatBoost là ứng viên offline. XGBoost là ứng viên khi chưa có phép đo cuối phiên. Đây là kết quả nghiên cứu nội bộ trên test lịch sử, chưa thay thế mô hình production.

|   features | model    |   cv_f1 |   f1_sd |    gap |   test_acc |   test_f1 |
|-----------:|:---------|--------:|--------:|-------:|-----------:|----------:|
|         19 | CatBoost |  0.9623 |  0.0073 | 0.0221 |     0.9796 |    0.9662 |
|         15 | XGB      |  0.9344 |  0.0186 | 0.0324 |     0.9515 |    0.9339 |

**Độ phủ giới hạn giá trị sử dụng.** Trong 4.848 khoảng test, 238 rỗng và 1.969 quá thưa. Còn 2.641 cửa sổ hợp lệ (54,48%). CatBoost đúng trên 53,36% toàn bộ khoảng, XGBoost 51,84%. Không suy rộng accuracy trên cửa sổ hợp lệ ra mọi thời điểm.

**Kiểm chứng 99,16%.** LightGBM tái lập đúng số cũ. Giữ test cũ và bỏ nhóm liên quan khỏi train làm accuracy còn 98,90%, Macro F1 từ 97,11% lên 97,22%. Chỉ bỏ ARTT trên split cũ làm accuracy còn 93,83%. Các chênh lệch này cho thấy ảnh hưởng của tập biến và phép chia khác nhau. Chưa thể quy toàn bộ điểm cao cho leakage hoặc loại trừ overfitting. Trong giao thức mới HistGB offline đạt 98,94% accuracy test nhưng chỉ 92,32% Macro F1 validation trung bình. Không đổi lựa chọn sau test.

**Hybrid.** Hai classifier đều giữ nguyên mọi dự đoán test khi thêm HDBSCAN ở cả hai cấu hình. Tỷ lệ thoát sớm 16,28% và 35,29% chưa chứng minh lợi ích tốc độ. Unknown còn giới hạn do xung đột Crave–YouTube. Cần thu thêm phiên độc lập, kiểm tra nguồn nhãn và thời điểm có đặc trưng trước khi cân nhắc triển khai.

| Phase | Trạng thái | Bằng chứng |
|---|---|---|
| 1. Audit | PASS | [Kiểm tra nguồn và phát hiện](DATA_LEAKAGE_AUDIT.md) |
| 2. Nhóm phiên | PASS | [7.381 cặp](duplicate_audit.csv), không giao nhóm theo quy tắc đã định |
| 3. Giao thức | PASS | [Khóa test lịch sử, nested 5 × 3](DATASET_VERSION_AND_SPLIT.md) |
| 4. Đặc trưng | PASS | [10/30/60 s, coverage và yield](FEATURE_ABLATION.md) |
| 5. Điều chuẩn | PASS | [324 lượt tìm tham số](MODEL_REGULARIZATION.md), [HDBSCAN và Hybrid](HDBSCAN_HYBRID_EVALUATION.md) |
| 6. Lựa chọn | PASS | [Gap, CI và từng lớp](GENERALIZATION_REPORT.md) |
| 7. Đối chứng | PARTIAL | [Đủ mô hình](MODEL_COMPARISON.md), mạng dùng ngân sách giảm, chỉ 6/7 phép thử Unknown đủ lớp |
| 8. Tính toán | PARTIAL | [Benchmark CPU](COMPUTATIONAL_BENCHMARK.md), chưa đo Doris và end-to-end |
| 9. Tài liệu | PASS | [So sánh có phân biệt nguồn](SOTA_COMPARISON.md) |
| 10. Bàn giao | PASS | [Tái lập](REPRODUCIBILITY.md), [14 biểu đồ](figures/), [kiểm tra](verify.py) |
