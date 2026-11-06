# Nền tảng phân tích lưu lượng 5G GAVIST

> Nền tảng phân tích luồng dữ liệu và dữ liệu lịch sử về lưu lượng 5G, được xây dựng theo Lambda Architecture.

Nền tảng phát lại dữ liệu lưu lượng từ CSV qua Apache Kafka, sau đó xử lý luồng dữ liệu theo hai nhánh độc lập:

- **Speed layer (lớp xử lý nhanh):** Spark Structured Streaming ghi dữ liệu tổng hợp gần thời gian thực vào PostgreSQL.
- **Batch layer (lớp xử lý theo lô):** Spark Structured Streaming lưu sự kiện thô dưới dạng Parquet trong RustFS. Một Spark batch job riêng chuyển đổi dữ liệu và nạp các bảng tổng hợp lịch sử vào Apache Doris.
- **Dashboard và giám sát:** Apache Superset truy vấn PostgreSQL và Doris. Prometheus thu thập metrics của dịch vụ để Grafana hiển thị.

PostgreSQL lưu dữ liệu HOT; RustFS lưu Parquet thô và đã xử lý; Doris phục vụ phân tích OLAP trên dữ liệu lịch sử. Metadata của Superset hiện dùng SQLite trên Docker volume bền vững, phù hợp cho một instance môi trường phát triển. Với production hoặc nhiều instance Superset, nên dùng một metadata database riêng.

## Kiến trúc

```text
CSV -> Python Producer -> Kafka
                         ├─ Speed: Spark Structured Streaming -> PostgreSQL -> Superset
                         └─ Batch: Spark Structured Streaming -> RustFS raw Parquet
                                  -> Spark batch -> RustFS processed Parquet
                                               └-> Apache Doris -> Superset

Prometheus -> metrics Kafka / Spark / Doris / hạ tầng -> Grafana
```

## Công nghệ sử dụng

| Thành phần | Công nghệ | Mục đích |
|---|---|---|
| Nạp dữ liệu | Python, Apache Kafka | Phát lại và phân phối các sự kiện lưu lượng |
| Xử lý luồng | Apache Spark Structured Streaming | Xử lý sự kiện Kafka cho hai nhánh HOT và COLD |
| Lưu trữ HOT | PostgreSQL | Lưu dữ liệu tổng hợp gần thời gian thực |
| Lưu trữ đối tượng | RustFS (tương thích S3) | Lưu Parquet thô và Parquet đã xử lý |
| Xử lý batch | Apache Spark | Chuyển đổi dữ liệu lịch sử |
| Kho dữ liệu | Apache Doris | Lưu dữ liệu tổng hợp lịch sử và phục vụ truy vấn OLAP |
| Dashboard | Apache Superset | Trực quan hóa dữ liệu PostgreSQL và Doris |
| Giám sát | Prometheus, Grafana | Thu thập và trực quan hóa metrics dịch vụ |
| Triển khai cục bộ | Docker, Docker Compose | Chạy nền tảng và các dịch vụ phụ thuộc |

## Yêu cầu

- Docker Desktop sử dụng Linux containers và WSL 2 trên Windows, hoặc Docker Engine trên Linux.
- Docker Compose v2.
- PowerShell trên Windows hoặc shell tương thích.
- Khuyến nghị máy có 16 GB RAM, trong đó Docker được cấp khoảng 12–14 GB.
- Các file CSV của dataset nằm trong thư mục trên máy chủ được cấu hình bởi `DATASET_HOST_DIR`.

Stack mặc định khởi động cả dashboard và monitoring. Với máy 16 GB RAM, tránh chạy batch ETL cùng lúc với các workload ngốn nhiều bộ nhớ.

## Bắt đầu

### 1. Lấy mã nguồn

```powershell
git clone https://github.com/itzKieuMinh05/Gavist5g-platform.git
Set-Location .\gavist5g-platform
```

### 2. Cấu hình và thông tin xác thực

Các thiết lập không nhạy cảm như cổng, tên database, topic, đường dẫn dataset và giới hạn tài nguyên được khai báo trực tiếp trong `docker-compose.yml`. Sửa giá trị tại service tương ứng nếu cần thay đổi.

Tạo file thông tin xác thực cục bộ:

```powershell
if (-not (Test-Path .env.credentials)) {
    Copy-Item .env.credentials.example .env.credentials
}
notepad .env.credentials
```

`.env.credentials` chứa user, mật khẩu và secret key. Thay giá trị mẫu bằng thông tin riêng; các biến bí danh cho cùng một thông tin xác thực phải giữ cùng giá trị. File này được Git bỏ qua. Không ghi credential thật trực tiếp vào `docker-compose.yml` hoặc commit file credential.

### 3. Build image và khởi động toàn bộ stack

```powershell
docker compose config --quiet
docker compose --profile tools --profile jobs build
docker compose up -d --build
docker compose ps
```

Lệnh `build` build tất cả image tùy chỉnh của project, bao gồm Spark, Doris, Superset và producer. Grafana, Prometheus, Kafka, PostgreSQL, RustFS và exporter dùng image có sẵn nên Docker sẽ tải image khi cần, không build lại từ source. Lệnh `up` khởi động toàn bộ dịch vụ chạy nền, bao gồm Grafana, Superset, Prometheus và exporters.

Producer, các job batch/backfill và Kafka UI vẫn dùng profile `tools`/`jobs` để tránh tự chạy ngoài ý muốn. Chạy riêng Kafka UI nếu cần:

```powershell
docker compose --profile tools up -d kafka-ui
```

Các dịch vụ khởi tạo như `kafka-init`, `rustfs-init`, `postgres-schema` và `doris-init` có thể hiển thị `Exited (0)` sau khi hoàn tất thành công. Kiểm tra trạng thái và log:

```powershell
docker compose ps
docker compose logs --tail=80 hot-stream cold-raw-stream
docker compose logs --tail=80 doris-fe doris-be doris-init
```

### 4. Chạy smoke test pipeline

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\test_pipeline.ps1
```

Script kiểm tra cấu hình Compose và chạy thử hai nhánh HOT/COLD với sáu bản ghi mẫu cùng các tài nguyên test riêng. Hãy chạy khi không có replay hoặc benchmark khác đang sử dụng chung các Spark service.

## Xử lý dataset

### 1. Chuẩn bị và phát lại các file CSV

Đặt các file CSV trong thư mục `DATASET_HOST_DIR` (mặc định `./data`), sau đó chạy:

```powershell
docker compose --profile tools run --rm data-producer
```

Producer gửi sự kiện vào Kafka. Pipeline sử dụng các trường như `Time`, `Length` và `ARTT` làm thời gian sự kiện, lưu lượng và RTT; các chiều phân tích cùng payload thô được giữ lại cho các bước xử lý sau. Mỗi Spark consumer có checkpoint riêng và đọc cùng một luồng Kafka.

### 2. Chờ nạp xong dữ liệu thô

Chờ `cold-raw-stream` tiêu thụ xong các sự kiện được phát lại trước khi chạy batch. Nếu chạy batch quá sớm, dữ liệu lịch sử có thể chưa đầy đủ.

```powershell
docker compose logs -f hot-stream cold-raw-stream
```

### 3. Chạy xử lý batch dữ liệu lịch sử

Sau khi raw stream đã bắt kịp Kafka:

```powershell
docker compose --profile jobs run --use-aliases --rm cold-batch
```

Batch job đọc `s3a://<bucket>/raw/traffic`, loại sự kiện trùng theo `event_id`, ghi Parquet đã xử lý vào `processed/lambda-v1/traffic/`, rồi nạp các bảng `traffic_hourly`, `traffic_daily` và `service_summary` vào Doris. Hiện tại batch đọc toàn bộ raw prefix; hãy benchmark trước khi tăng quy mô dataset.

Khi phát lại dữ liệu lịch sử nhanh, watermark của streaming có thể bỏ sót một số sự kiện. Sau khi raw stream bắt kịp, tạm dừng HOT stream và chạy backfill từ RustFS:

```powershell
docker compose stop hot-stream
docker compose --profile jobs run --use-aliases --rm hot-backfill
docker compose start hot-stream
```

## Địa chỉ truy cập dịch vụ

| Dịch vụ | Địa chỉ | Ghi chú |
|---|---|---|
| Kafka | `localhost:9092` | Nạp sự kiện |
| Kafka UI | `http://localhost:8081` | Tùy chọn; profile `tools` |
| Spark Master UI | `http://localhost:8088` | Ứng dụng và worker Spark |
| RustFS API | `http://localhost:9000` | Lưu trữ tương thích S3 |
| RustFS Console | `http://localhost:9001` | Duyệt các object đã lưu |
| PostgreSQL | `localhost:5432` | Dữ liệu tổng hợp HOT |
| Doris FE web UI | `http://localhost:8030` | Giao diện web; cổng cấu hình bởi `DORIS_FE_HTTP_PORT` |
| Doris SQL | `localhost:9030` | Giao thức MySQL cho SQL client; cổng cấu hình bởi `DORIS_FE_QUERY_PORT` |
| Superset | `http://localhost:8085` | Dashboard PostgreSQL và Doris |
| Grafana | `http://localhost:3000` | PostgreSQL và Prometheus |
| Prometheus | `http://localhost:9090` | Metrics |

Có thể đổi cổng trong `docker-compose.yml`. Để kết nối Doris bằng SQL client như DBeaver, chọn driver MySQL, host `localhost`, port `9030`, rồi nhập database và credential Doris trong `.env.credentials`. Superset tự đăng ký datasource PostgreSQL và Doris khi khởi tạo. Grafana được cấu hình sẵn datasource PostgreSQL và Prometheus. Prometheus thu thập metrics, không lưu sự kiện lưu lượng.

Doris client có thể chạy bên trong mạng Compose:

```powershell
docker compose --profile tools run --rm doris-client --host=doris-fe --port=9030 --user=gavist5g --database=gavist5g_warehouse --execute "SELECT * FROM traffic_hourly ORDER BY event_date DESC, hour_bucket DESC LIMIT 20"
```

Thay user và database cho khớp với cấu hình trong `docker-compose.yml` và `.env.credentials`.

## Spark session

Các pipeline dùng chung [`create_spark`](./pipelines/spark_session.py) để sử dụng cấu hình Spark thống nhất của project:

```python
spark = create_spark("my_job")
df = spark.read.parquet("s3a://bucket/path")
spark.stop()
```

Bộ nhớ driver/executor của Spark, Kafka connector và cấu hình network được đặt trong Docker Compose và `spark-submit`.

## Benchmark

Thực hiện theo hướng dẫn tại [`benchmark/README.md`](./benchmark/README.md). Để kết quả có thể so sánh, hãy dùng cùng dataset và cùng cấu hình tài nguyên Docker; ghi lại thời gian chạy producer, thời gian Spark batch, số dòng và mức sử dụng tài nguyên cao nhất.

## Dữ liệu bền vững và xử lý sự cố

Kiểm tra tình trạng dịch vụ, log và cấu hình Compose bằng các lệnh:

```powershell
docker compose ps
docker compose logs --tail=100 <service>
docker compose config --quiet
```

Dừng các container thông thường mà vẫn giữ dữ liệu trong named volume:

```powershell
docker compose down
```

Để xóa toàn bộ dữ liệu đã lưu của project và khởi động lại từ đầu:

```powershell
docker compose down --volumes --remove-orphans
docker compose --profile tools --profile jobs build --no-cache
docker compose up -d --build
```

**Cảnh báo:** `docker compose down --volumes` sẽ xóa vĩnh viễn các named volume, bao gồm dữ liệu Kafka, PostgreSQL, object RustFS, dữ liệu Doris, Superset home, trạng thái Grafana/Prometheus và Spark checkpoint.

Với deployment đã có dữ liệu, hãy chạy migration database tường minh trước khi khởi động phiên bản dịch vụ mới. Không xóa persistent volume để thay thế cho việc migration.

## Cấu trúc project

```text
ingestion/                         Python Kafka producer
pipelines/hot/                     HOT streaming và PostgreSQL sink
pipelines/cold/                    Raw Parquet và Doris batch ETL
infrastructure/postgres/           PostgreSQL schema và migrations
infrastructure/doris/              Doris image, cấu hình và khởi tạo
infrastructure/superset/           Superset image và cấu hình
infrastructure/grafana/            Cấu hình datasource và dashboard Grafana
infrastructure/prometheus/         Cấu hình scrape Prometheus
scripts/test_pipeline.ps1          Smoke test pipeline với tài nguyên riêng
benchmark/                         Hướng dẫn benchmark
docs/                              Tài liệu kiến trúc và triển khai
docker-compose.yml                 Dịch vụ, profile và persistent volume
.env.credentials.example           File mẫu thông tin xác thực cục bộ
```
