# Kết luận nghiên cứu ML trên GAViST5G

**Đã hoàn tất các thí nghiệm nội bộ. Giữ nguyên hệ thống hiện tại để chờ duyệt.** Dữ liệu huấn luyện lấy từ bảng Doris [traffic_event_fact](../data/doris_snapshot.json), gồm 913.987 sự kiện trong 122 phiên theo tên tệp. Nghiên cứu chỉ đọc dữ liệu. Phần đối chiếu bài báo tạm hoãn theo yêu cầu.

## Mức 99,91% có đáng tin không?

RF nhị phân chạy lại theo quy trình cũ đúng **2.314/2.316 cửa sổ, đạt 99,9136%**. Trên cách chia mới giữ riêng nhóm phiên liên quan, RF cùng tham số đúng **2.322/2.325, đạt 99,8710%**. Ngưỡng đơn trên phân vị 95 của băng thông cũng phân biệt Gaming và Streaming rất tốt. Điểm cao có cơ sở trên bộ dữ liệu này.

Không xác nhận được đúng lần chạy lịch sử vì thiếu bản chụp và danh sách 53 phiên ngày 03/12. Với Hybrid cũ, 369 cửa sổ không nhận được nhãn. Độ chính xác trên toàn bộ test chạy lại là 84,0674%. [Xem phép kiểm tra gốc](original_model_audit.md).

## Nhận diện ứng dụng

Chọn trước khi mở test dựa trên Macro F1 theo nhóm, độ dài cửa sổ và thời gian tính toán. Các số sau dùng 26 phiên từ 20 nhóm giữ riêng.

| Mục tiêu | Phương án | Đúng / đủ dữ liệu | Accuracy | Macro F1 | Phần cửa sổ đủ dữ liệu | Tính một mẫu p50 |
|---|---|---:|---:|---:|---:|---:|
| Gaming hoặc Streaming | XGBoost 10 giây | 6.831 / 6.883 | 99,24% | 0,9914 | 52,57% | 1,29 ms |
| 7 ứng dụng | RF 60 giây | 1.108 / 1.124 | 98,58% | 0,9655 | 51,02% | 4,96 ms |
| 7 ứng dụng qua hai tầng | XGBoost 30 giây | 2.210 / 2.325 | 95,05% | 0,8844 | 53,06% | 3,06 ms |

**Điểm cần xử lý trước khi tích hợp là độ phủ.** Trong 2.203 khoảng 60 giây, 1.079 khoảng không đủ 20 giây quan sát. Phần được giữ chứa 81,77% số giây có bản ghi. Netflix chỉ có 3 cửa sổ đủ điều kiện và PrimeVideo chỉ có 1 nhóm kiểm tra. 14 trong 16 lỗi thuộc các cặp trò chơi. Thời gian tính chưa bao gồm chờ đóng cửa sổ hay truyền dữ liệu.

![Phần cửa sổ được giữ theo từng ứng dụng](../figures/summary/application_coverage.png)

## Kiến nghị

Giữ RF 60 giây làm ứng viên nghiên cứu cho 7 lớp. Hybrid cho cùng nhãn trên test và có thông lượng thấp hơn. Xác minh 10 cặp Crave–YouTube trùng tín hiệu, thu thêm phiên ở thời điểm và mạng mới cho các lớp ít dữ liệu, sau đó đánh giá riêng các khoảng thưa trên một tập mới. Chưa có dữ liệu Apple TV. Chưa đủ căn cứ thay mô hình đang vận hành.

[Báo cáo chi tiết](FINAL_ML_EVALUATION.md) · [Bảng 51 cấu hình](../results/final_summary.csv) · [Phản hồi từng yêu cầu](professor_feedback_matrix.md) · [Đề xuất tích hợp](integration_plan.md)
