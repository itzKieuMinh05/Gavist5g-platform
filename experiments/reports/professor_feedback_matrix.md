# Đối chiếu yêu cầu nghiên cứu

Bảng tóm lược các câu hỏi trong hướng dẫn ML. Cột cuối nêu giới hạn của kết luận và việc cần xác minh.

| Câu hỏi | Bằng chứng đã thu | Kết luận và giới hạn |
|---|---|---|
| 99,91% đến từ đâu? | [Benchmark cũ](../results/archived_baseline_check.csv) đúng 1.113/1.114. [RF chạy lại](../results/original_baseline.csv) đúng 2.314/2.316. | Cùng mức làm tròn. Thiếu bản chụp và danh sách 53 phiên cũ để tái lập chính xác. Hybrid cũ từ chối 369 lần trên dữ liệu hiện tại. |
| Có rò rỉ dữ liệu không? | [Kiểm tra trùng](leakage_audit.md) tìm được 9 nhóm liên quan ở cả hai phía của lần chia cũ trên Doris hiện tại, trong đó có 4 cặp khác nhãn tách đôi. | Cách chia nghiên cứu giữ các nhóm tách biệt. Cần xác nhận nguồn nhãn Crave–YouTube. Không quy nguyên nhân cho lần đo lịch sử. |
| Điểm nhị phân cao có hợp lý? | [Cây một ngưỡng](binary_mechanism.md) trên p95 Mbps đạt 99,8726% ngoài fold ở 30 giây. RF tham số cũ đạt 99,8710% trên test theo nhóm. | Cường độ truyền tách hai nhóm rất rõ trong dữ liệu đã thu. Chưa suy rộng sang lưu lượng hỗn hợp. |
| Có nhận diện từng ứng dụng? | [7 nhãn thật](../results/application_test_coverage.csv) dùng RF 60 giây, Macro F1 test 0,9655. 14/16 lỗi nằm giữa các trò chơi. | Chưa có lớp Apple TV và chưa kiểm tra nhận dạng ngoài tập nhãn. |
| RTT và chuỗi thời gian đóng góp gì? | [Ablation](../results/paired_ablation_effects.csv) trên RF 30 giây. Thêm biến thời gian vào ABC tăng Macro F1 gộp 0,0360. Thêm RTT vào ABD tăng 0,0260 với khoảng 95% chứa 0. | [Đổi thời điểm](../results/context_time_challenges.csv) cho thấy RTT có thể làm giảm khả năng khái quát. Cần tách ảnh hưởng môi trường thu. |
| Có dấu hiệu học quá khớp? | [Đường học](../results/learning_curves_summary.csv) và [khoảng cách train–CV](../results/overfitting_analysis.csv). Với RF 60 giây, Macro F1 train 0,9981 và CV 0,9267. | Còn khoảng cách. Cửa sổ cùng phiên dễ làm điểm kiểm định cao giả tạo. |
| Nên quan sát bao lâu? | [Quyết định trước test](pretest_decision.md) chọn 10 giây cho hai nhóm, 60 giây cho bảy ứng dụng. | 60 giây giữ 1.124/2.203 khoảng test. Ứng dụng phát thưa cần nghiên cứu thêm. |
| Hybrid và phân cấp có lợi không? | [Phân tuyến](../results/paired_hybrid_benchmark.csv) và [lỗi phân cấp](../results/final_test_hierarchy.csv). Hybrid 60 giây cho cùng nhãn với RF. Phân cấp có 114 lỗi ở mô hình con và 1 lỗi cổng. | Với bảy ứng dụng trên dữ liệu này, RF trực tiếp là ứng viên đã khóa. |
| Chi phí tính toán bao nhiêu? | [Benchmark](benchmark_methodology.md) RF 60 giây p50 4,96 ms, p95 7,00 ms, lô 128 khoảng 16.025 cửa sổ mỗi giây. | CPU đơn luồng, tính từ ma trận giây đã căn. Chưa đo độ trễ của toàn hệ thống. |
| Đã so sánh nghiên cứu bên ngoài? | [Nhật ký](search_log.md) lưu công việc sàng lọc trước khi đổi phạm vi. | Tạm hoãn theo yêu cầu. Chưa đối chiếu hay tái lập bài báo. |
| Đã thay mô hình thật chưa? | [Kế hoạch](integration_plan.md) tách phiên bản và cơ chế khôi phục. | Chưa tích hợp, chờ duyệt. |

[Báo cáo cuối](FINAL_ML_EVALUATION.md) · [Danh sách tệp và mã kiểm tra](run_manifest.json)
