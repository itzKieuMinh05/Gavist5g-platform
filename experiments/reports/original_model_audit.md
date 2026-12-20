# Phase 01 · Kiểm tra mô hình gốc và tái lập trên Doris

**PARTIAL** — Tái lập được mức làm tròn 99,91% cho RF trên bản chụp hiện tại. Hybrid có kết quả khác. Thiếu bản chụp sự kiện và danh sách phiên của lần đo cũ nên chưa thể tái lập chính xác cohort cũ.

## Hai lần đo có mẫu số khác nhau

Ngày 03/12/2026, [JSON benchmark gốc](../../benchmark/results/cold_path_20261203_081008.json) ghi 228.101 sự kiện, 53 phiên, 5.081 cửa sổ (3.967 train, 1.114 test, 11 phiên test). Cả hai mô hình đều đúng 1.113/1.114. Ma trận theo thứ tự Gaming, Streaming là [[628, 0], [1, 485]]. Tính lại được accuracy 99.910233%, Macro F1 0.999087. Đây là phép kiểm tra số học độc lập. Bảy Unknown của Hybrid trong archive thuộc toàn tập, không thuộc test.

Ngày chạy nghiên cứu, truy vấn chỉ đọc trên **gavist5g_warehouse.traffic_event_fact** trả về 913,987 sự kiện, 370,202,152,099 byte và 122 tên file. Thời gian từ 2024-05-10 10:57:45 đến 2024-09-18 20:40:51. Không có bản ghi lịch sử trong ai_model_metrics hay ai_predictions tại lúc chụp. Không tìm thấy model nhị phân lưu sẵn trong repository trước nghiên cứu. Mã cũ huấn luyện lại trong bộ nhớ. Không gọi quy trình ghi bảng hoặc thay đổi state.

| application   |   files |   events |   windows |   global_files |   local_files |
|:--------------|--------:|---------:|----------:|---------------:|--------------:|
| Crave         |      10 |    64057 |      1033 |              0 |            10 |
| LOL           |      20 |   171701 |      2504 |             11 |             9 |
| Netflix       |      12 |    47642 |       180 |              0 |            12 |
| PrimeVideo    |      11 |    84556 |       990 |              0 |            11 |
| TFT           |      14 |   121884 |      1883 |              6 |             8 |
| VAL           |      12 |    60518 |       975 |              8 |             4 |
| YouTube       |      43 |   363629 |      5539 |             14 |            29 |

Tổng cộng 13,104 cửa sổ. Số phiên ở đây là số tên file phân biệt. Quan hệ cùng lượt thu dù khác file được kiểm tra ở Phase 02. Cơ chế nguồn của [producer](../../ingestion/producer.py) dùng đường dẫn và số thứ tự làm event_id. Dữ liệu dùng để tính đặc trưng, nhãn và huấn luyện đều từ Doris. Đối chiếu checksum từng CSV và thứ tự cột Time, Length, ARTT với Doris cho 122/122 file trùng khớp. Bản chụp tách event_id tại dấu hai chấm cuối thành session_id và seq. Dấu vân tay trước và sau truy vấn trùng nhau, bao gồm số ID phân biệt, tổng byte, tổng RTT và biên thời gian. Xem [metadata và schema](../data/doris_snapshot.json) và [inventory theo nguồn](../results/dataset_inventory.csv). Trường org có cả nhà cung cấp nội dung và mạng truy cập. Tổ chức không có tiền tố AS và khác Unknown duy nhất của mỗi file được dùng làm chỉ dấu mạng truy cập, kèm quốc gia của các dòng đó.

## Kết quả chạy lại

| variant    | model   | split   |   windows |   sessions |   correct |   accuracy |   macro_f1 |   coverage |   unknown |     fit_ms |   predict_ms |
|:-----------|:--------|:--------|----------:|-----------:|----------:|-----------:|-----------:|-----------:|----------:|-----------:|-------------:|
| benchmark  | RF      | train   |     10788 |         98 |     10780 |   0.999258 |   0.999231 |   1.000000 |         0 | 253.318500 |     7.250300 |
| benchmark  | Hybrid  | train   |     10788 |         98 |      8723 |   0.808584 |   0.846327 |   0.808862 |      2062 | 663.592800 |   403.959100 |
| benchmark  | RF      | test    |      2316 |         24 |      2314 |   0.999136 |   0.999116 |   1.000000 |         0 | 253.318500 |     4.883700 |
| benchmark  | Hybrid  | test    |      2316 |         24 |      1947 |   0.840674 |   0.884722 |   0.840674 |       369 | 663.592800 |   128.543900 |
| production | RF      | train   |     10788 |         98 |     10780 |   0.999258 |   0.999231 |   1.000000 |         0 | 249.380400 |     8.295500 |
| production | Hybrid  | train   |     10788 |         98 |      8723 |   0.808584 |   0.846327 |   0.808862 |      2062 | 688.555600 |   954.648200 |
| production | RF      | test    |      2316 |         24 |      2314 |   0.999136 |   0.999116 |   1.000000 |         0 | 249.380400 |     6.250000 |
| production | Hybrid  | test    |      2316 |         24 |      1947 |   0.840674 |   0.884722 |   0.840674 |       369 | 688.555600 |   184.201100 |

RF đúng 2,314/2,316 (99.9136%). Hybrid đúng 1,947/2,316 (84.0674%) khi tính mọi lần từ chối là chưa phân loại đúng. Hybrid từ chối 369 cửa sổ, trong đó 367 Gaming và 2 Streaming. Độ chính xác trên phần Hybrid nhận dự đoán là 100.00% với coverage 84.07%. Hai cách chọn validation có số lượt đi qua nhánh khác nhau, dù cùng kết quả test. Thời gian trong bảng là một lần đo cục bộ, chưa phải benchmark có lặp. SQL gốc và tổng hợp pandas mất 9.518 giây.

[Ma trận đầy đủ cả Unknown](../results/original_confusion.csv) · [Tuyến dự đoán](../results/original_routing.csv) · [Mã phiên và luật](../configs/legacy_splits_and_rules.json) · [Dự đoán từng cửa sổ](../data/legacy_predictions.parquet)

## Đường đi của dữ liệu và rủi ro

1. [Tiền xử lý gốc](../../scripts/run_cold_ml.py#L171) bỏ hậu tố :số, gom byte mỗi giây theo phiên, ứng dụng và nhãn, nhân 8/1.000.000 để tính Mbps. Cửa sổ 30 s theo đồng hồ, không trượt, tối thiểu 10 giây quan sát. Tính mean_mbps, std_mbps (ddof 0), max_mbps, p95_mbps, burst_ratio = max/mean (0 nếu mean = 0) trên giây có dữ liệu. Không có RTT trong năm biến.
2. [Chia phiên](../../scripts/run_cold_ml.py#L279) xáo danh sách tên file đã sắp xếp bằng random.Random(42) theo nhãn nhị phân, làm tròn 20% test từng nhãn. RF 30 cây sâu tối đa 5. [Benchmark](../../scripts/benchmark_cold_path.py#L379) khởi tạo lại RNG 42 cho validation, [production](../../scripts/run_cold_ml.py#L320) dùng tiếp bộ sinh cũ.
3. StandardScaler, HDBSCAN (min_cluster_size 100, min_samples 15, prediction_data) và RF được fit trên toàn bộ train trước khi lập validation nội bộ. Nhánh luật dùng thành viên có độ mạnh ≥0,70. Chấp nhận đa số nếu purity ≥0,99 hoặc stump sâu 1, tối thiểu 15 mẫu mỗi lá. Luật cần ít nhất 30 cửa sổ validation từ hai phiên, đúng ≥99%. Validation nội bộ đã tham gia học cấu trúc cụm và scaler. Đây là điểm yếu của bước duyệt luật. Chưa có chứng cứ nhãn test ngoài đi vào fit trực tiếp.
4. [Routing](../../scripts/run_cold_ml.py#L382) dùng approximate_predict. Ngoài cụm, RF chỉ trả nhãn khi xác suất tối đa ≥1,0. RF dự phòng cho điểm còn lại. [Ma trận hai nhãn cũ](../../scripts/run_cold_ml.py#L441) bỏ các dự đoán Unknown, còn accuracy tính trên mọi cửa sổ. Dự đoán dashboard chứa cả train và test. Thời gian predict-all trong archive không phải độ trễ một mẫu.
5. [Mã thí nghiệm](../scripts/01_baseline.py) gọi truy vấn tạo cửa sổ gốc và trích nguyên khối fit/predict từ hai script, dừng trước khi ghi. Chỉ giới hạn HDBSCAN và thư viện tính toán về một luồng. Python hiện tại 3.12.10, archive 3.11.5, không có khóa phiên bản thư viện lịch sử.

## Khả năng khôi phục cohort lịch sử

| application   |   current_files |   current_events |   archive_events |   archive_peak_ms |   archive_MB |   files_with_compatible_peak |   candidate_whole_file_subsets | possible_subset_sizes   |
|:--------------|----------------:|-----------------:|-----------------:|------------------:|-------------:|-----------------------------:|-------------------------------:|:------------------------|
| YouTube       |              43 |           363629 |            40073 |          184.0000 |   33077.9100 |                           26 |                              0 | none                    |
| PrimeVideo    |              11 |            84556 |            66485 |          315.0000 |    6327.2200 |                           11 |                              0 | none                    |
| Netflix       |              12 |            47642 |             8216 |           51.0000 |    6138.7800 |                            4 |                              1 | 3                       |
| LOL           |              20 |           171701 |            82947 |          133.0000 |     592.5000 |                           19 |                              0 | none                    |
| VAL           |              12 |            60518 |             9413 |          150.0000 |     199.2400 |                           11 |                              0 | none                    |
| TFT           |              14 |           121884 |            20967 |          135.0000 |     122.8000 |                           14 |                              0 | none                    |

Kiểm kê các tập con gồm file nguyên vẹn theo từng ứng dụng, bắt buộc khớp số event, RTT cực đại và tổng byte trong sai số làm tròn 0,005 MB của archive. Có 5/6 ứng dụng không có nghiệm. Archive cũng thiếu Crave và kết thúc trước bản hiện tại 3 giây. Thiếu bản chụp gốc, phiên hoặc offset, không thể xác định các đoạn file cũ. Không chọn một tập con theo độ chính xác. Kết quả này chỉ dùng cho audit, không dùng làm dữ liệu validation để chọn mô hình mới.

Tham khảo mô tả nguồn và thiết bị của Hassanein, Hashemi và Shirmohammadi (2025), [IEEE Data Descriptions](https://doi.org/10.1109/IEEEDATA.2025.3572868). File ở đây là bản tổng hợp theo giây. Không có mã người dùng, thiết bị hoặc trận đấu chuẩn trong schema.


## Tái lập Phase 01

Cần Doris tại localhost và thông tin đăng nhập cục bộ có sẵn. Tạo lại trong bản sao nghiên cứu trống để bảo toàn artifact.

Seed gốc 42. Chạy tuần tự, giới hạn 1 luồng tính toán trên AMD Ryzen 7 5700U with Radeon Graphics (15.34 GiB RAM), Python 3.12.10. Phiên bản đầy đủ trong [reproducibility.json](../results/reproducibility.json) và [tệp khóa](../configs/requirements.lock). Lệnh từ thư mục gốc, dùng môi trường riêng.

~~~powershell
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/01_snapshot.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/01_baseline.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/01_inventory.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/01_report.py
~~~
