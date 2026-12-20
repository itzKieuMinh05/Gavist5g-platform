# Phạm vi, dữ liệu và tái lập

Snapshot đọc từ Doris được khóa bằng SHA-256 8f309aa351b5371954727f182f5a7b8f5c6d80eac06ed8cabbfbf56892e98c4b. Manifest nhóm versioned ở thư mục experiments/results của giai đoạn cũ. Đối soát 122 SHA-256 CSV gốc, 88 tệp nền tảng và 687 artifact lịch sử. Các fold ngoài giữ đủ bảy lớp, nhóm test lịch sử được loại trước khi tạo ma trận học. Kiểm kê nguồn dữ liệu theo từng tệp nằm trong prior_integrity.json. Ứng viên V2 có 86 phiên và 76 nhóm. V1 chỉ khôi phục tệp thuộc nhóm development.

Máy AMD Ryzen 7 5700U with Radeon Graphics, RAM 15.34 GiB, Python 3.12.10. Các phép học cố định seed 42, BLAS và bộ học giới hạn một luồng. Benchmark riêng tiến trình và ghim CPU logic. Một số phép học độc lập chạy đồng thời, nên thời gian fit trong các nghiên cứu phụ chỉ mang tính mô tả. [Môi trường](../configs/environment.json) · [Thông số đã khóa](../configs/candidate_lock.json) · [Nhật ký các subphase](../results/subphase_register.csv).

Kiểm tra bản hiện có từ thư mục gốc.

~~~powershell
.\experiments\.venv\Scripts\python.exe -B experiments/phase09/tests/verify.py
~~~

Để tái lập, chuẩn bị bản sao workspace giữ toàn bộ Phase 01–08 cùng snapshot và thư viện đã khóa. Trong **bản sao** của phase09 chỉ giữ scripts/ và tests/. Mỗi script từ chối ghi đè kết quả CSV. Thứ tự chạy bằng cùng Python như lệnh trên, thay đường dẫn script tương ứng.

~~~text
study.py
accounting.py
robust.py
progressive.py
sensitivity.py
adaptive_latency.py
literature.py
papers.py
timing.py
freeze.py
operations.py
extra_checks.py
finalize.py
closeout.py
~~~

Chạy progressive.py trước sensitivity.py. Để đo thời gian ổn định hơn, chạy từng lệnh tuần tự. Các số kiểm tra lịch sử có chủ đích gắn với snapshot cụ thể. Năm hình PNG ở figures/. Tập kiểm tra nội bộ xác nhận đếm cửa sổ, tính hữu hạn, ngưỡng, tách nhóm, artifact và kích thước các bảng. Kiểm tra SHA trong logs/phase09_manifest.json khi di chuyển thư mục.

Các bảng F1 theo nhóm dữ liệu tính trên nhãn hiện diện trừ khi đã định rõ bảy nhãn. Trong per_application_coverage.csv, cột macro_f1 chỉ xét mẫu mang nhãn thật đó. Dùng policy_class_metrics.csv cho precision, recall và F1 một-chống-còn-lại đúng trên quần thể đầy đủ. Đơn vị ms cho timing, s cho quan sát và huấn luyện, MiB cho bộ nhớ. Tổng độ trễ cục bộ gồm thời gian quan sát giả định cộng thời gian xử lý. Khoảng tin cậy dùng bootstrap nguyên nhóm, không nhân cỡ mẫu khi phát lại.

Các mã thời gian riêng C–F không được thu độc lập. Nhật ký lưu thời gian chung thay vì phân bổ giả cho từng bước. Điểm thiếu trong báo cáo học thuật dùng N/A. [Phương pháp thu thập](dataset_semantics.md) và [quyết định V3/V2](label_conflict_audit.md).

