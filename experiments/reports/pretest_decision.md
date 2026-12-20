# Quyết định trước khi mở test

Dùng các dự đoán ngoài fold trên development. Tất cả ứng viên có đủ 86 phiên và dự đoán mọi cửa sổ đạt điều kiện. Chọn riêng từng tác vụ và chọn chung cho phân loại ứng dụng. Chỉ số xếp hạng là trung bình Macro F1 của bốn fold. Trong khoảng 0,01 so với tốt nhất, ưu tiên cửa sổ ngắn nhất rồi chi phí tính toán thấp. Trong biên 5% của chi phí thấp nhất, chọn Macro F1 cao nhất, sau đó dung lượng nhỏ hơn rồi ID. Đo chi phí trên các batch development sau refit, gồm tính đặc trưng từ giây đã căn hàng và suy luận, 3 lần làm nóng và 21 batch 128 cửa sổ.

| scope        | id                          |   val_macro_f1 |       sd |   window_coverage |   signal_coverage |   dev_us_per_window |
|:-------------|:----------------------------|---------------:|---------:|------------------:|------------------:|--------------------:|
| binary       | fixed_binary_XGBoost_AB10   |       0.989905 | 0.003427 |          0.525985 |          0.842878 |           11.017188 |
| multiclass   | fixed_multiclass_RF_ABCD60  |       0.926682 | 0.035011 |          0.545444 |          0.798363 |           72.031250 |
| hierarchical | hierarchical_XGBoost_ABCD30 |       0.911405 | 0.046252 |          0.570598 |          0.826305 |           46.773438 |
| application  | fixed_multiclass_RF_ABCD60  |       0.926682 | 0.035011 |          0.545444 |          0.798363 |           72.031250 |

So sánh xác nhận đã định trước gồm 51 bộ ước lượng. Có 28 mô hình Phase 04, tám đối chứng A30 cố định, RF tham số gốc trên split mới, ứng viên được chọn và các đối chứng cùng điều kiện. Không dùng test chọn lại. Các cấu hình tham gia vòng tính chi phí nhưng vắng trong danh sách đã khóa sẽ không được đánh giá test.

[Quy tắc](../configs/ablation_plan.json) · [Xếp hạng đầy đủ](../results/selection_ranking.csv) · [Các mô hình đã khóa](../results/locked_registry.csv)
