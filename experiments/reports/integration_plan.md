# Đề xuất tích hợp sau khi duyệt

**Trạng thái hiện tại là chờ duyệt.** Đây là thiết kế để xem xét. Chưa tạo bảng hay view, chưa đưa mô hình vào tác vụ cold, hot hoặc dashboard, chưa thay đổi Docker Compose và Lambda Architecture.

## 1. Điều kiện trước khi thử nghiệm trên hệ thống

- Xác minh nguồn nhãn của 10 cặp Crave–YouTube. Thu thêm các phiên độc lập, đặc biệt cho Netflix và PrimeVideo, với mạng, thời điểm và thiết bị đa dạng. Xác nhận đơn vị phiên có thể xác định khi phục vụ mà không dùng tên ứng dụng. Trong bộ hiện có, đường dẫn có thể lộ nhãn và chỉ phục vụ tách phiên.
- Quyết định mức chấp nhận cho độ phủ, F1 từng lớp, thời gian từ khi nhận sự kiện tới dự đoán và tỷ lệ từ chối. Cần thống nhất các mức này trước đợt kiểm tra độc lập mới. Chưa có SLA trong yêu cầu. Không dùng lại 26 phiên test để điều chỉnh.
- Đăng ký trước một thí nghiệm riêng cho các khoảng quan sát thưa và so tác động của RTT trên các đợt thu khác thời gian. Phân biệt thiếu sự kiện với lưu lượng bằng không. Chỉ thêm Apple TV khi có nhãn và phiên thật.
- Chỉ khởi động giai đoạn tích hợp khi chủ dự án duyệt thiết kế, mô hình và phạm vi thử nghiệm. Mọi bước tiếp theo trong tài liệu đều là đề xuất.

## 2. Đóng gói phiên bản

| Thành phần | Dữ liệu cần lưu |
|---|---|
| Định danh | task, model_id, model_version bất biến, SHA-256, mã nguồn, phiên bản Python và thư viện, thời điểm huấn luyện |
| Dữ liệu | SHA-256 snapshot, danh sách chia theo nhóm và chính sách loại trừ, từ điển nhãn theo đúng thứ tự, phiên bản schema |
| Tính đặc trưng | Tên, thứ tự, đơn vị, kích thước cửa sổ, ngưỡng quan sát, cách căn mốc thời gian và quy tắc xử lý thiếu, bộ biến đổi đã fit |
| Chứng cứ | Điểm theo lớp, độ phủ, khoảng bất định, benchmark, danh sách ca kiểm thử, trạng thái và người duyệt |
| Khôi phục | Phiên bản trước, con trỏ phiên bản đang phục vụ và bộ kiểm tra tương thích của cả hai phiên bản |

Ứng viên 7 lớp là [fixed_multiclass_RF_ABCD60](../models/phase05/fixed_multiclass_RF_ABCD60.joblib), RF 60 cây, độ sâu tối đa 12, 31 đặc trưng và tối thiểu 20 giây quan sát. Ứng viên nhị phân độc lập là [fixed_binary_XGBoost_AB10](../models/phase05/fixed_binary_XGBoost_AB10.joblib), 14 đặc trưng, tối thiểu 4 giây quan sát trong 10 giây. Hai tác vụ có cửa sổ riêng. Không ghép thành mô hình hai tầng mới.

Dùng [khóa mô hình](../configs/model_lock.json), [đặc tả](feature_spec.md), [mã bộ học](../scripts/learners.py) và [phiên bản thư viện](../configs/requirements.lock) để dựng gói tái lập. Tệp joblib phụ thuộc lớp Python của thí nghiệm. Xác minh chữ ký hoặc checksum từ nguồn tin cậy, mã lớp, danh sách biến và phiên bản trước khi nạp. Nếu thiếu thành phần, giữ luồng cũ. Việc huấn luyện lại sinh phiên bản riêng và phải qua kiểm thử mới.

## 3. Hợp đồng với Doris và dashboard

[DDL hiện tại](../../infrastructure/doris/init/traffic_warehouse.sql) và [mã cold ML](../../scripts/run_cold_ml.py) dùng khóa ai_predictions gồm run_id, model, session_id, window_start. Bảng hiện có chứa năm biến băng thông cũ. ai_model_metrics dùng khóa run_id, model. Không tận dụng tên model để ngầm trộn nhiều độ dài cửa sổ hoặc thay nghĩa của actual_label. Giữ nguyên các bảng và truy vấn hiện tại, kể cả ai_confusion_matrix và các bảng cụm.

Đề xuất một vùng riêng cho kết quả thử nghiệm sau khi được duyệt.

| Bảng dự kiến | Khóa logic | Cột và hành vi chính |
|---|---|---|
| ai_runs_v2 | run_id, task, model_version | Liên kết snapshot, schema, feature_version, label_version, mã mô hình, trạng thái xác nhận và thời điểm hoàn tất |
| ai_predictions_v2 | run_id, task, model_version, window_s, session_key, window_start | Thời điểm kết thúc, observed_seconds, trạng thái, predicted_label có thể rỗng, phiên bản đặc trưng, thời điểm suy luận. Dùng mã phiên thay cho đường dẫn gốc |
| ai_metrics_v2 | run_id, task, model_version, window_s, split, slice_id | Số phiên, nhóm, tổng cửa sổ, số đủ điều kiện, số nhận nhãn, độ phủ, số đúng, accuracy, Macro F1, p50 và p95 kèm đơn vị |
| ai_confusion_v2 | Khóa của metrics cộng nhãn thực và nhãn dự đoán | Số trường hợp. Báo riêng trạng thái thiếu dữ liệu, chưa có nhãn thực và từ chối |

Kiểu thời gian và cách lưu múi giờ phải khớp bảng fact. Kiểm tra độ dài chuỗi khóa, giới hạn cột và kiểu số trên phiên bản Doris đang dùng trước khi duyệt DDL. Gắn nhãn thật sau suy luận qua khóa phiên và cửa sổ. Chỉ chấm trên dự đoán có nhãn thật hợp lệ. Không dùng nhãn, địa chỉ, metadata môi trường hoặc timestamp tuyệt đối làm đầu vào. Không ép lớp gần nhất khi không đủ dữ liệu. Mô hình 7 lớp chưa kiểm chứng khả năng phát hiện ứng dụng mới.

Dashboard đọc view theo run_id hoàn tất và phiên bản đã duyệt. Hiển thị rõ tác vụ, độ dài cửa sổ, khoảng ngày, phần cửa sổ có kết quả, tỷ lệ giây được giữ, Macro F1, F1 từng lớp cùng số nhóm, ma trận nhầm lẫn và phân vị thời gian. Tách giờ chờ quan sát, thời gian tính và thời gian vận chuyển. Hiển thị “chưa có nhãn” khi chưa thể tính chất lượng. Không cộng kết quả ở các độ dài khác nhau thành cùng một mẫu số.

## 4. Quy trình thử nghiệm và khôi phục

1. Đọc bản sao chỉ đọc của traffic_event_fact qua cold path. Giữ thứ tự giây, tổng byte, cách lấy trung bình RTT, cửa sổ trái đóng phải mở và ngưỡng đã khóa. Chọn quy tắc sự kiện đến trễ và chốt cửa sổ với chủ hệ thống trước khi thử nghiệm trực tuyến.
2. Phát lại một tập được duyệt trong môi trường cách ly. Kiểm tra đủ nhãn, tổng số cửa sổ kể cả khoảng trống, sai lệch số thực, thứ tự biến và nhãn dự đoán. Thử ghi lặp cùng khóa và chạy lại sau gián đoạn để phát hiện nhân bản.
3. Sau phê duyệt, cho ứng viên chạy song song ở chế độ quan sát. Tách vùng ghi, không thay nguồn đọc hot, không can thiệp Kafka, checkpoint Spark, dữ liệu gốc hoặc các consumer cũ. Chỉ đánh dấu một run hoàn tất sau khi đối chiếu tổng và checksum.
4. Theo dõi phân bố RTT và băng thông, tỷ lệ thiếu, thay đổi cơ cấu nhóm, tỷ lệ nhận nhãn, F1 khi có nhãn xác nhận, lỗi schema, tải CPU và độ trễ theo phiên bản. Chỉ xem xét chuyển view sau báo cáo độc lập và một lần duyệt tiếp theo.
5. Nếu lỗi hợp đồng dữ liệu, kiểm tra checksum thất bại hoặc các chỉ số vi phạm mức đã duyệt, ngừng xuất bản phiên bản mới, trả con trỏ đọc về phiên bản cũ và xác nhận bằng truy vấn đối soát. Nếu đang ở bước quan sát thì dừng riêng tác vụ thử. Giữ nhật ký, phiên bản lỗi và dữ liệu cũ để điều tra. Không xóa bảng hoặc volume.

[Quay lại báo cáo](FINAL_ML_EVALUATION.md)
