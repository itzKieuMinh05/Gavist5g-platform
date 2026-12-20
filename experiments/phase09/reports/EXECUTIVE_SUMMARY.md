# Phase 09 · Độ phủ và khả năng khái quát của mô hình GAViST5G

**RF 60 giây có thể phân loại toàn bộ cửa sổ có dữ liệu trên development.** Khi huấn luyện lại với ngưỡng một giây, mô hình offline đúng **7.692/8.165**, đạt **94,21% accuracy** và **0,9424 Macro F1**. Có 131 cửa sổ hoàn toàn rỗng. Trên tổng 8.296 khoảng, độ phủ là **98,42%**, tỷ lệ vừa có dự đoán vừa đúng là **92,72%**. Đây là kiểm định nội bộ trên 86 phiên, 76 nhóm. Cả 26 phiên test lịch sử được cách ly khỏi mọi phép học và chọn lựa mới.

[Quyết định mô hình](MODEL_SELECTION.md) · [Tái lập](EXPERIMENT_REPRODUCIBILITY.md) · [Tóm tắt](EXECUTIVE_SUMMARY.md) · [Kết quả toàn bộ ứng viên](../results/candidate_validation.csv).

| Trường hợp | Kết quả development |
|---|---|
| RF offline 60 giây | 94,21% accuracy, Macro F1 0,9424, bao phủ 100% cửa sổ có dữ liệu |
| RF trực tuyến 30 giây | Macro F1 0,8537, chỉ dùng băng thông và động học |
| Netflix / YouTube | 841/841 và 3.635/3.635 cửa sổ có dữ liệu được chấm |
| Nhãn chưa thấy | RF từ chối nhầm 34,9% lớp đã biết |
| Xung đột nhãn | Mười cặp khác nhãn cần xác minh. Bỏ cả hai phía còn sáu lớp |

Trên cùng 4.525 cửa sổ dày, mô hình học rộng hơn mất 69 dự đoán đúng. HDBSCAN không thay đổi nhãn RF trong phân loại đóng. RTT được đo cuối phiên, nên giữ cho phân tích offline. Đã khóa bốn cấu hình nghiên cứu. **Chờ duyệt trước khi tích hợp.** [Báo cáo cuối](PHASE09_FINAL_REPORT.md).

