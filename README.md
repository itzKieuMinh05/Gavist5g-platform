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

**Random Forest 60 giây chạy offline nhận diện đúng 7.692/8.165 cửa sổ có dữ liệu**, đạt 94,21% accuracy và 0,9424 Macro F1 gộp. Bảy ứng dụng gồm Crave, League of Legends, Netflix, Prime Video, Teamfight Tactics, Valorant và YouTube.

Phase 09 dùng bản chụp `gavist5g_warehouse.traffic_event_fact` gồm **913.987 sự kiện từ 122 tệp**. Sau khi loại 10 tệp YouTube chồng lấn với Crave, nhóm nghiên cứu dùng 86 phiên thuộc 76 nhóm để kiểm định chéo 4 fold và giữ riêng 26 phiên test lịch sử. Các mô hình dưới đây là ứng viên nghiên cứu đang chờ duyệt.

| Tác vụ | Mô hình | Cửa sổ | Accuracy | Macro F1 train | Macro F1 CV ± SD | Huấn luyện | Xử lý p50 / p95 |
|---|---|---:|---:|---:|---:|---:|---:|
| Game / video | XGBoost | 10 s | 98,46% | 0,9844 | 0,9801 ± 0,0063 | 0,44 s | 0,93 / 1,18 ms |
| 7 ứng dụng trực tuyến | RF | 30 s | 85,01% | 0,9314 | 0,8482 ± 0,0177 | 1,11 s | 2,96 / 3,49 ms |
| 7 ứng dụng trực tuyến | RF | 60 s | 87,27% | 0,9660 | 0,8732 ± 0,0130 | 0,66 s | 3,07 / 4,29 ms |
| 7 ứng dụng offline | RF | 60 s | 94,21% | 0,9935 | 0,9383 ± 0,0091 | 0,52 s | 2,95 / 3,57 ms |

Accuracy gộp các dự đoán ngoài fold. Macro F1 train và CV lấy trung bình theo fold. Benchmark dùng một luồng CPU Ryzen 7 5700U, lấy trung bình 3 lần huấn luyện trên phần train của fold 0. p50/p95 đo thời gian trích đặc trưng và dự đoán một cửa sổ đã căn theo giây, chưa tính thời gian quan sát và truyền dữ liệu.

### Độ phủ và giới hạn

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
