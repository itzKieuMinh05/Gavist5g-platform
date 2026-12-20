# Nghiên cứu ML trên dữ liệu Doris

**Bắt đầu với [tóm tắt kết quả](reports/executive_summary.md) và [báo cáo cuối](reports/FINAL_ML_EVALUATION.md).** Bản này chờ duyệt, chưa tích hợp. Đã tạm hoãn so sánh bài báo theo yêu cầu.

| Cần xem | Tệp |
|---|---|
| Lần chạy 99,91% và lý do điểm cao | [Kiểm toán](reports/original_model_audit.md) · [Đối chứng](reports/binary_mechanism.md) |
| Cách chia, độ phủ và biến đầu vào | [Quy tắc](reports/evaluation_protocol.md) · [Phiên](results/split_manifest.csv) · [Đặc trưng](reports/feature_spec.md) |
| Huấn luyện và chọn mô hình | [Kiểm định theo nhóm](reports/training_report.md) · [Quyết định trước test](reports/pretest_decision.md) · [Chẩn đoán](reports/development_diagnostics.md) |
| Kết quả và chi phí | [51 cấu hình](results/final_summary.csv) · [F1 và độ phủ](results/application_test_coverage.csv) · [Benchmark](reports/benchmark_methodology.md) |
| Phạm vi và phương án tích hợp | [Các câu hỏi](reports/professor_feedback_matrix.md) · [Kế hoạch](reports/integration_plan.md) · [Manifest](reports/run_manifest.json) |

## Kiểm tra bản hiện có

Tại thư mục gốc repository, lệnh sau kiểm tra checksum, fold, số liệu, tệp dự đoán và liên kết. Không huấn luyện, ghi vào Doris hay nạp mô hình.

~~~powershell
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/08_audit.py
~~~

Bản xác nhận này gắn với snapshot, các tệp dữ liệu nội bộ, tệp gốc của dự án và môi trường ghi trong [reproducibility.json](results/reproducibility.json). Mã kiểm tra phát hiện khi tệp gốc hoặc môi trường đã thay đổi. Tệp ẩn của môi trường và cache không nằm trong danh mục kết quả. Dữ liệu cấp phiên, snapshot và tệp mô hình được lưu cục bộ. Không phát tán dữ liệu hoặc nạp tệp mô hình từ nguồn chưa xác minh.

## Tái lập độc lập

Dùng bản sao biệt lập cùng trạng thái mã nguồn và dữ liệu. Chỉ giữ mã nghiên cứu, cấu hình thư viện, các tài liệu viết tay và nhật ký tìm kiếm cũ. Chuẩn bị cây thư mục rỗng cho các đầu ra mới, Python 3.12.10 và [các phiên bản đã dùng](configs/requirements.lock). Chạy các lệnh trong phần tái lập của mỗi báo cáo theo thứ tự 01–08. Không dùng lại thư mục kết quả cũ để chạy một lượt mới. Mỗi bước xác nhận đầu ra trước khi chuyển tiếp. Phase 01 cần quyền đọc Doris. Từ Phase 02 trở đi dùng bản chụp đã kiểm tra. Việc thay đổi snapshot hoặc máy đo có thể làm thay đổi kết quả và quyết định dựa vào thời gian.

Với Phase 07, dùng lại configs/literature_queries.json và results/doi_metadata.json để ghi nhận phạm vi tạm hoãn. Với Phase 08, giữ ba tài liệu viết tay gồm executive_summary.md, professor_feedback_matrix.md và integration_plan.md, kiểm tra lại nội dung nếu dữ liệu thay đổi. Mã tổng hợp gắn với các mẫu số của đợt này, có kiểm tra để chặn nhầm dữ liệu. Không chỉnh khóa hoặc tái dùng test để lựa chọn phiên bản mới.
