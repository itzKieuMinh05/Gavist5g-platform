# GAVIST5G · Phân tích lưu lượng 5G

GAVIST5G phát lại [dữ liệu GAViST5G](https://www.kaggle.com/datasets/ahassanein/aggregated-gaming-and-video-streaming-traffic-for-5g) qua Kafka, xử lý theo kiến trúc Lambda và dùng dữ liệu lịch sử trong Apache Doris để huấn luyện mô hình nhận diện ứng dụng.

```text
CSV → Python Producer → Kafka
                        ├─ HOT  → Spark Structured Streaming → PostgreSQL → Superset
                        └─ COLD → Spark Structured Streaming → RustFS (Parquet)
                                  → Spark Batch → Apache Doris → Superset
```

Prometheus thu thập số liệu vận hành để hiển thị trên Grafana. RustFS giữ dữ liệu thô phục vụ phát lại và khôi phục lịch sử.

## Kết quả huấn luyện và đánh giá ML

### COLD · Phân loại 7 ứng dụng ở cửa sổ 30 giây

**CatBoost đạt 96,62% Macro F1 khi phân tích offline. XGBoost đạt 93,39% Macro F1 khi bỏ ARTT.** Cả hai kết quả đều tính trên 2.641 cửa sổ test hợp lệ, tương ứng **54,48%** tổng số khoảng quan sát. Đây là các ứng viên nghiên cứu, chưa thay thế mô hình production.

Bộ dữ liệu gồm 913.987 sự kiện từ 122 phiên của Crave, LOL, Netflix, Prime Video, TFT, Valorant và YouTube. [Kiểm toán dữ liệu](experiments/multiclass_generalization/DATA_LEAKAGE_AUDIT.md) phát hiện 10 cặp Crave–YouTube có sự kiện trùng nhau nhưng khác nhãn. Nhóm giữ nguyên nhãn nguồn và xếp các phiên liên quan vào cùng nhóm.

- **Chia dữ liệu.** 93 phiên thuộc 76 nhóm dùng để phát triển mô hình. 29 phiên thuộc 20 nhóm dành cho test. Không có nhóm giao nhau theo [quy tắc phân nhóm](experiments/multiclass_generalization/DATASET_VERSION_AND_SPLIT.md). Tập test có các phiên đã dùng trong nghiên cứu trước nên chưa thể xác nhận khả năng tổng quát hóa trên dữ liệu thu mới.
- **Chọn mô hình.** Kiểm định chéo phân tầng theo nhóm với 5 fold ngoài và 3 fold trong. Mô hình được chọn trước khi chấm test, dựa trên Macro F1, độ ổn định, kết quả từng lớp, chênh lệch train–validation và chi phí tính toán.
- **Thời điểm dự đoán.** Bộ 19 đặc trưng dùng ARTT từ phép ping cuối phiên, phù hợp với phân tích offline. Bộ 15 đặc trưng bỏ cả 4 biến ARTT để đánh giá khả năng dự đoán khi cửa sổ đóng. Độ trễ toàn hệ thống chưa được đo.

#### So sánh mô hình ở 30 giây

F1 CV là Macro F1 trung bình trên 5 fold ngoài. Accuracy và F1 test được tính trên các cửa sổ hợp lệ của tập test lịch sử.

| Mô hình | F1 CV · 19 biến | Accuracy test · 19 biến | F1 test · 19 biến | F1 CV · 15 biến | Accuracy test · 15 biến | F1 test · 15 biến |
|---|---:|---:|---:|---:|---:|---:|
| CatBoost | 96,23% | 97,96% | 96,62% | 91,76% | 93,37% | 90,65% |
| XGBoost | 93,07% | 98,67% | 97,44% | 93,44% | 95,15% | 93,39% |
| Random Forest | 95,17% | 97,99% | 96,53% | 92,94% | 94,89% | 92,54% |
| HDBSCAN + RF | 95,16% | 97,99% | 96,53% | 92,88% | 94,89% | 92,54% |
| LightGBM | 94,46% | 98,26% | 96,56% | 93,18% | 94,21% | 92,38% |
| HDBSCAN + LightGBM | 94,56% | 98,26% | 96,56% | 93,00% | 94,21% | 92,38% |
| HistGradientBoosting | 92,32% | 98,94% | 98,35% | 93,04% | 94,96% | 93,47% |

CatBoost có Macro F1 CV **96,23% ± 0,73 điểm phần trăm** với 19 biến. XGBoost đạt **93,44% ± 1,86 điểm phần trăm** với 15 biến. Chênh lệch Macro F1 giữa train và validation lần lượt là 2,21 và 3,24 điểm phần trăm. [Kết quả từng lớp và khoảng tin cậy](experiments/multiclass_generalization/GENERALIZATION_REPORT.md) · [Đối chứng CNN, BiLSTM-Attention, Transformer và 3 nhóm QoS](experiments/multiclass_generalization/MODEL_COMPARISON.md)

#### Độ phủ ở 10, 30 và 60 giây

Ở 30 giây, trong 4.848 khoảng test có 238 khoảng rỗng và 1.969 khoảng không đủ 10 giây dữ liệu. Tính trên **toàn bộ 4.848 khoảng**, CatBoost 19 biến dự đoán đúng 53,36% và XGBoost 15 biến dự đoán đúng 51,84%.

Để so sánh kích thước cửa sổ, bảng dưới dùng cùng một cấu hình Random Forest cố định ở cả ba độ rộng. Accuracy dùng mẫu số là số cửa sổ hợp lệ. Hai cột cuối tính cả khoảng rỗng và khoảng thưa vào mẫu số.

| Cửa sổ | Độ phủ | Accuracy · 19 biến | Accuracy · 15 biến | Đúng trên tổng số · 19 biến | Đúng trên tổng số · 15 biến |
|---|---:|---:|---:|---:|---:|
| 10 s | 52,40% | 97,05% | 88,62% | 50,85% | 46,43% |
| 30 s | 54,48% | 98,14% | 89,55% | 53,47% | 48,78% |
| 60 s | 52,48% | 98,75% | 94,61% | 51,83% | 49,65% |

[Phân tích cửa sổ và ARTT](experiments/multiclass_generalization/FEATURE_ABLATION.md) · [Độ phủ theo ứng dụng](experiments/multiclass_generalization/coverage_metrics.csv)

#### Hybrid HDBSCAN và ứng dụng chưa biết

HDBSCAN phân loại sớm 16,28% cửa sổ test với 19 biến và 35,29% với 15 biến. Khi kết hợp với RF hoặc LightGBM, bước này giữ nguyên mọi dự đoán trên test và tăng thời gian suy luận. [Benchmark CPU](experiments/multiclass_generalization/COMPUTATIONAL_BENCHMARK.md)

Thử nghiệm phát hiện `Unknown` lần lượt giữ một ứng dụng ngoài tập train. Chỉ 6/7 trường hợp còn đủ sáu lớp huấn luyện. Khi giữ lại YouTube, quy tắc tách nhóm cũng loại toàn bộ Crave khỏi train. Các điểm số trong bảng trên chỉ áp dụng cho 7 ứng dụng đã biết. [Kết quả phát hiện Unknown](experiments/multiclass_generalization/HDBSCAN_HYBRID_EVALUATION.md)

<details>
<summary>Kiểm chứng kết quả LightGBM 99,16% trên cách chia cũ</summary>

Trên cùng 3.079 cửa sổ test của notebook, LightGBM đạt lại 99,16% accuracy. Cách chia cũ có 6 nhóm liên quan xuất hiện ở cả train và test. Khi loại các nhóm này khỏi train, accuracy còn 98,90% và Macro F1 tăng từ 97,11% lên 97,22%. Nếu chỉ bỏ ARTT trên cách chia cũ, accuracy còn 93,83%. Các phép thử này chưa đủ để quy toàn bộ điểm số cao cho rò rỉ dữ liệu. [Số liệu chạy lại](experiments/multiclass_generalization/legacy_replay.csv)

</details>

[Báo cáo tổng kết](experiments/multiclass_generalization/FINAL_REPORT.md) · [Biểu đồ](experiments/multiclass_generalization/figures/) · [Hướng dẫn tái lập](experiments/multiclass_generalization/REPRODUCIBILITY.md)

### Phase 09 · Kiểm định chéo theo nhóm phiên

Phase 09 xử lý các tệp chồng lấn và chia nhóm phiên khác với notebook COLD dùng đủ 122 phiên. Vì vậy, không thể suy ra mức cải thiện giữa hai thí nghiệm bằng cách so sánh trực tiếp điểm số.

**Random Forest 60 giây chạy offline nhận diện đúng 7.692/8.165 cửa sổ có dữ liệu**, đạt 94,21% accuracy và 0,9424 Macro F1 gộp. Bảy ứng dụng gồm Crave, League of Legends, Netflix, Prime Video, Teamfight Tactics, Valorant và YouTube.

Phase 09 dùng bản chụp `gavist5g_warehouse.traffic_event_fact` gồm **913.987 sự kiện từ 122 tệp**. Sau khi loại 10 tệp YouTube chồng lấn với Crave, nhóm nghiên cứu dùng 86 phiên thuộc 76 nhóm để kiểm định chéo 4 fold và giữ riêng 26 phiên test lịch sử. Các mô hình dưới đây là ứng viên nghiên cứu đang chờ duyệt.

| Tác vụ | Mô hình | Cửa sổ | Accuracy | Macro F1 train | Macro F1 CV ± SD | Huấn luyện | Xử lý p50 / p95 |
|---|---|---:|---:|---:|---:|---:|---:|
| Game / video | XGBoost | 10 s | 98,46% | 0,9844 | 0,9801 ± 0,0063 | 0,44 s | 0,93 / 1,18 ms |
| 7 ứng dụng trực tuyến | RF | 30 s | 85,01% | 0,9314 | 0,8482 ± 0,0177 | 1,11 s | 2,96 / 3,49 ms |
| 7 ứng dụng trực tuyến | RF | 60 s | 87,27% | 0,9660 | 0,8732 ± 0,0130 | 0,66 s | 3,07 / 4,29 ms |
| 7 ứng dụng offline | RF | 60 s | 94,21% | 0,9935 | 0,9383 ± 0,0091 | 0,52 s | 2,95 / 3,57 ms |

Accuracy gộp các dự đoán ngoài fold. Macro F1 train và CV lấy trung bình theo fold. Benchmark dùng một luồng CPU Ryzen 7 5700U, lấy trung bình 3 lần huấn luyện trên phần train của fold 0. p50/p95 đo thời gian trích đặc trưng và dự đoán một cửa sổ đã căn theo giây, chưa tính thời gian quan sát và truyền dữ liệu.

#### Độ phủ và giới hạn của Phase 09

- **Độ phủ 60 giây** tăng từ 54,54% lên **98,42%** khi huấn luyện lại với tối thiểu 1 giây quan sát thay cho 20 giây. Mô hình xử lý đủ 841 cửa sổ Netflix và 3.635 cửa sổ YouTube có dữ liệu. Trong 8.296 khoảng có 131 khoảng rỗng. Trên cùng 4.525 cửa sổ đủ 20 giây, mô hình mới dự đoán đúng ít hơn 69 trường hợp.
- **RTT** được đo cuối phiên. Mô hình offline dùng 32 đặc trưng, gồm RTT và mật độ quan sát. Hai mô hình RF trực tuyến dùng 19 đặc trưng băng thông và diễn biến lưu lượng.
- **Nhãn Crave và YouTube** còn 10 cặp tệp chồng lấn cần xác minh. Kết quả bảy lớp dựa trên giả định giữ phía Crave. Khi loại cả hai phía, dữ liệu còn sáu lớp.
- **Mốc 99,91%** thuộc bài toán nhị phân. RF chạy lại theo cách chia cũ đạt 99,9136% và đạt 99,8710% khi tách nhóm phiên liên quan. [Kiểm toán mô hình gốc](experiments/reports/original_model_audit.md)

[Báo cáo Phase 09](experiments/phase09/reports/PHASE09_FINAL_REPORT.md) · [Chọn mô hình](experiments/phase09/reports/MODEL_SELECTION.md) · [Tái lập thí nghiệm](experiments/phase09/reports/EXPERIMENT_REPRODUCIBILITY.md)

## Chạy cục bộ

Cần Docker Compose v2, Linux containers, PowerShell và dữ liệu CSV trong `data/`. Khuyến nghị RAM 16 GB cho toàn bộ hệ thống. Máy 8 GB có thể [chạy theo từng pha](docs/OPERATIONS.md#chạy-trên-máy-8-gb-ram).

**1. Tạo cấu hình đăng nhập** tại thư mục gốc và thay các giá trị mẫu trong `.env.credentials`.

```powershell
if (-not (Test-Path .env.credentials)) {
    Copy-Item .env.credentials.example .env.credentials
}
notepad .env.credentials
```

**2. Khởi động và nạp CSV** qua Kafka vào RustFS.

```powershell
docker compose config --quiet
docker compose --profile tools --profile jobs build
docker compose up -d kafka rustfs spark-master spark-worker cold-raw-stream
docker compose --profile tools run --rm data-producer
docker compose logs -f cold-raw-stream
```

**3. Nạp Doris và mở dashboard.** Chờ [Spark UI](http://localhost:8088) cho thấy COLD đã xử lý hết dữ liệu Kafka. Nhấn Ctrl+C để thoát xem log rồi chạy một job batch tại một thời điểm.

```powershell
docker compose --profile jobs run --use-aliases --rm cold-batch
docker compose up -d
docker compose ps
```

Batch ghi sự kiện vào `traffic_event_fact` theo `event_id` và làm mới `traffic_hourly`, `traffic_daily`, `service_summary`. Kết nối Doris bằng giao thức MySQL tại `localhost:9030`.

[Superset](http://localhost:8085) · [Grafana](http://localhost:3000) · [Prometheus](http://localhost:9090) · [Hướng dẫn vận hành và xử lý sự cố](docs/OPERATIONS.md) · [Benchmark pipeline](benchmark/README.md)
