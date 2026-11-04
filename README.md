# GAVIST 5G Traffic Analytics Platform

Lambda Architecture cho phân tích traffic 5G. Python replay CSV chính thức vào Kafka; từ Kafka, hai Spark pipelines độc lập phục vụ HOT và COLD:

```text
CSV -> Python Producer -> Kafka
                         ├─ Speed: Spark Structured Streaming -> PostgreSQL -> Superset realtime
                         └─ Batch: Spark Structured Streaming -> RustFS raw Parquet
                                  -> Spark batch -> RustFS processed Parquet
                                               └-> Apache Doris -> Superset OLAP
Prometheus -> Kafka/Spark/Doris/infrastructure metrics -> Grafana
```

PostgreSQL chỉ nhận dữ liệu HOT. RustFS lưu raw và processed Parquet. Doris lưu aggregate lịch sử. Không sử dụng Airflow, Trino, Iceberg hay MariaDB. Superset metadata dùng SQLite trên named volume, phù hợp cho một instance development; production/multi-instance cần metadata database riêng.

## Yêu cầu

- Docker Desktop với Linux containers/WSL2 trên Windows, hoặc Docker Engine và Docker Compose v2.
- Máy 16 GB RAM; cấp 12-14 GB cho Docker tùy mức sử dụng. Nếu thiếu RAM, chỉ bật profile dashboard/monitoring khi cần và không chạy batch cùng lúc với nhiều job khác.
- PowerShell.

## 1. Cấu hình môi trường

```powershell
Set-Location 'D:\Desktop\big-data-proj\gavist5g-platform'
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Đặt các credential riêng trong `.env` trước khi sử dụng. Các biến thường cần chỉnh:

- `DATASET_HOST_DIR`: thư mục CSV trên host, mặc định `./data`; `DATASET_DIR` là đường dẫn trong container.
- `REPLAY_SPEED`: `0` gửi nhanh nhất và giữ timestamp gốc; `1` pacing theo event-time.
- `KAFKA_EXTERNAL_HOST`: địa chỉ broker cho client ngoài Docker.
- `RUSTFS_ACCESS_KEY`, `RUSTFS_SECRET_KEY`, `RUSTFS_BUCKET`.
- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`.
- `DORIS_USER`, `DORIS_PASSWORD`, `DORIS_DB`.
- `SUPERSET_SECRET_KEY`, Superset/Grafana admin credentials và ports.

Dataset chính thức trong `data` có 122 CSV, khoảng 914 nghìn record. Smoke test chỉ dùng sáu dòng đầu của `YouTubeTampereAgg.csv`.

## Đưa source code lên GitHub (không push CSV)

### 1. Tạo repository trên GitHub

Trên GitHub chọn **New repository**, đặt tên repository, chọn Public/Private, rồi tạo repository **trống** (không thêm README, `.gitignore` hoặc license vì project đã có các file này). Sao chép URL HTTPS của repository, dạng `https://github.com/<username>/<repository>.git`.

### 2. Khởi tạo Git và kiểm tra file trước khi push

Trong PowerShell:

```powershell
Set-Location 'D:\Desktop\big-data-proj\gavist5g-platform'
git init
git branch -M main
git add .
git status --short
```

`.gitignore` loại toàn bộ `data/`, mọi file `*.csv`, `.env` và file sinh ra. Xác nhận không có CSV trong danh sách Git chuẩn bị commit:

```powershell
$csvFiles = git ls-files --cached | Select-String -Pattern '\.csv$'
if ($csvFiles) {
    $csvFiles
    throw 'CSV is staged/tracked. Remove it from the Git index before committing.'
}
Write-Host 'OK: no CSV files are staged.'
```

Nếu lỡ stage CSV, bỏ chúng khỏi Git index (file trên máy vẫn được giữ), sau đó kiểm tra lại:

```powershell
git rm --cached -r -- '*.csv'
git status --short
```

Không dùng `git add -f` cho CSV. Không commit `.env`; chỉ commit `.env.example` không chứa secret thật.

### 3. Commit và push

Thay URL bên dưới bằng URL repository vừa tạo:

```powershell
git commit -m "Initial project upload"
git remote add origin https://github.com/<username>/<repository>.git
git push -u origin main
```

Khi GitHub yêu cầu đăng nhập, dùng browser authentication/Git Credential Manager hoặc personal access token như mật khẩu HTTPS (không ghi token vào source code). Những lần push tiếp theo:

```powershell
git add .
git status --short
git commit -m "Describe your changes"
git push
```

## 2. Lệnh đầy đủ để build và khởi động lần đầu

Chạy lần lượt trong PowerShell từ thư mục project. Đảm bảo Docker Desktop đang chạy ở chế độ Linux containers và đã chỉnh credential trong `.env`.

```powershell
Set-Location 'D:\Desktop\big-data-proj\gavist5g-platform'
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

Lệnh này build image Spark và Doris, rồi khởi động Kafka KRaft, Spark, PostgreSQL, RustFS, Doris FE/BE và hai streaming jobs. Kafka topic, RustFS bucket, PostgreSQL schema và Doris database/tables được khởi tạo tự động. Image Superset được build ở bước bật profile dashboard bên dưới. Đợi các dịch vụ chính có trạng thái `healthy`. `postgres-schema`, `kafka-init`, `rustfs-init` và `doris-init` là tác vụ khởi tạo một lần; chúng kết thúc ở `Exited (0)` là bình thường:

```powershell
docker compose ps
docker compose logs --tail=80 doris-fe doris-be doris-init
docker compose logs --tail=80 hot-stream cold-raw-stream
```

Chạy kiểm tra tích hợp trên sáu dòng dữ liệu mẫu (tạo test topic/bảng/prefix riêng):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\test_pipeline.ps1
```

Sau khi smoke test thành công, có thể bật dashboard và monitoring:

```powershell
docker compose --profile analytics --profile monitoring up -d --build
docker compose ps
```

Nếu muốn mở Kafka UI, bật riêng service này; không chạy `up` cho toàn bộ profile `tools`, vì profile này còn có producer one-shot:

```powershell
docker compose --profile tools up -d kafka-ui
```

Producer nạp dataset chính thức:

```powershell
docker compose --profile tools run --rm data-producer
```

Producer gửi dữ liệu vào Kafka. Chỉ chạy cold batch sau khi `cold-raw-stream` đã tiêu thụ xong replay; nếu chạy ngay sau producer, batch có thể đọc thiếu raw data. Sau khi xác nhận raw ingestion hoàn tất, chạy:

```powershell
docker compose --profile jobs run --use-aliases --rm cold-batch
```

Với replay lịch sử nhanh, chạy HOT backfill theo mục 4 bên dưới để phục hồi các event có thể bị watermark bỏ qua.

Các dữ liệu PostgreSQL, RustFS, Doris, Kafka và Spark checkpoints lưu trong named volumes. `docker compose up -d --build` không xóa dữ liệu; không cần `--no-cache` cho build thông thường.

Với deployment đã có dữ liệu, hãy dừng HOT writer và chạy migration tường minh trước khi bật code mới:

```powershell
docker compose stop hot-stream
docker compose run --rm postgres-schema
docker compose up -d --build
```

Sau khi raw consumer bắt kịp Kafka, chạy HOT backfill từ RustFS để tái tạo lịch sử. Checkpoint `hot-v2` cũ được giữ nguyên; job mới dùng `hot-v3`.

Muốn xóa sạch dữ liệu Docker và dựng lại từ đầu (Kafka, PostgreSQL, RustFS, Doris, Superset, Grafana và Spark checkpoints), chạy:

```powershell
docker compose down --volumes --remove-orphans
docker compose build --no-cache
docker compose up -d --build
docker compose --profile analytics --profile monitoring up -d
```

`down --volumes` xóa vĩnh viễn các named volumes; không chạy nếu cần giữ dữ liệu. Lệnh cuối bật thêm Superset/Grafana và Prometheus/exporters. Kafka UI có thể bật riêng bằng `docker compose --profile tools up -d kafka-ui` (không dùng `up` cho toàn bộ profile `tools`, vì profile này cũng chứa producer).

## Spark session ngắn gọn

Các pipeline dùng chung [`create_spark`](./pipelines/spark_session.py); không cần lặp `.config(...)` ở từng job. S3 endpoint và Spark defaults tập trung trong `spark-defaults.conf`; credentials được thêm tự động từ environment. Mỗi pipeline chỉ cần:

```python
spark = create_spark("my_job")
df = spark.read.parquet("s3a://bucket/path")
spark.stop()
```

Driver/executor memory, Kafka connector và network flags vẫn nằm ở Docker Compose / `spark-submit`, không phải cấu hình lặp lại khi tạo `SparkSession`.

Theo dõi log các stream đang chạy:

```powershell
docker compose logs -f hot-stream cold-raw-stream
```

## 3. Smoke test

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\test_pipeline.ps1
```

Script kiểm tra Compose, tạo topic test tách biệt, gửi sáu record, chạy HOT/COLD jobs rồi đối chiếu PostgreSQL và Doris. Raw Parquet và bảng test được giữ lại để kiểm tra; topic Kafka test được xóa sau khi xác nhận. Nên chạy test khi không có replay/benchmark đang sử dụng cùng các Spark services.

## 4. Nạp dataset chính thức

1. Đặt CSV dưới `DATASET_HOST_DIR` (mặc định `.\data`).
2. Dataset dùng `Time`, `Length`, `ARTT`; pipeline chuẩn hóa chúng thành event time, bytes và RTT milliseconds. `Protocol`, `Connection`, `Org`, vị trí và scope/service là các chiều phân tích. `Source`/`Destination` còn trong raw payload.
3. Gửi dữ liệu:

```powershell
docker compose --profile tools run --rm data-producer
```

Producer đọc các CSV theo timestamp, gán `event_id` ổn định theo file và dòng, dùng `event_id` làm Kafka key. Hai Spark consumers có checkpoint độc lập nên mỗi path nhận cùng stream; Kafka retention mặc định là 24 giờ.

Khi replay lịch sử nhanh, đợi cold raw consumer bắt kịp Kafka trước khi chạy backfill HOT. Tạm dừng speed stream trong lúc backfill để tránh ghi đồng thời:

```powershell
docker compose stop hot-stream
docker compose --profile jobs run --use-aliases --rm hot-backfill
docker compose start hot-stream
```

Chạy batch ETL sau khi raw ingestion hoàn tất:

```powershell
docker compose --profile jobs run --use-aliases --rm cold-batch
```

Batch đọc `s3a://<bucket>/raw/traffic`, loại duplicate theo `event_id`, ghi processed Parquet vào `processed/lambda-v1/traffic/`, rồi nạp `traffic_hourly`, `traffic_daily`, `service_summary` vào Doris. Bảng Doris dùng Unique Key/merge-on-write để batch replay an toàn. Batch hiện đọc lại toàn bộ raw prefix; hãy benchmark theo `benchmark/README.md` trước khi tăng quy mô.

RustFS Console cho phép duyệt object key, kích thước và thời gian cập nhật; Parquet không hiển thị như CSV nên cần đọc bằng Spark để xem từng dòng. Raw Parquet được partition theo `event_date` và lưu `event_id` cùng Kafka topic/partition/offset/timestamp để truy vết. Doris quản lý schema/catalog cho các aggregate curated; hiện không có external catalog cho raw Parquet.

## 5. Serving & monitoring

| Thành phần | URL hoặc truy cập | Vai trò |
|---|---|---|
| Kafka | `localhost:9092` | Ingestion/replay buffer |
| Kafka UI | `http://localhost:8081` | Kafka topics/messages, profile `tools` |
| Spark Master UI | `http://localhost:8088` | Spark apps/workers |
| RustFS API / Console | `http://localhost:9000` / `http://localhost:9001` | S3 storage và object browser |
| PostgreSQL | `localhost:5432` | HOT aggregates |
| Doris | MySQL protocol `localhost:9030` | Historical OLAP; port có thể chưa publish ra host |
| Superset | `http://localhost:8085` | PostgreSQL + Doris dashboards |
| Grafana | `http://localhost:3000` | PostgreSQL HOT + Prometheus |
| Prometheus | `http://localhost:9090` | Metrics, profile `monitoring` |

```powershell
docker compose --profile tools up -d kafka-ui
docker compose --profile analytics up -d grafana superset
docker compose --profile monitoring up -d prometheus kafka-exporter node-exporter cadvisor
```

Superset HOT datasource trỏ tới PostgreSQL; COLD datasource trỏ tới Doris bằng MySQL protocol. Doris FE/BE metrics được scrape tại `/metrics` trên ports 8030/8040. Prometheus không lưu traffic events.

Truy vấn nhanh:

```powershell
docker compose exec postgres psql -U gavist5g -d gavist5g_warehouse -c "SELECT * FROM hot.traffic_minute_agg ORDER BY window_start DESC LIMIT 20"
docker compose --profile tools run --rm doris-client --host=doris-fe --port=9030 --user=gavist5g --database=gavist5g_warehouse --execute "SELECT * FROM traffic_hourly ORDER BY event_date DESC, hour_bucket DESC LIMIT 20"
```

Thay credentials/database theo `.env`. Trong RustFS Console, raw Parquet nằm dưới `raw/traffic/` và batch output dưới `processed/lambda-v1/traffic/`; dùng Doris hoặc Superset để truy vấn aggregate lịch sử.

## 6. Benchmark

Làm theo runbook tại [benchmark/README.md](./benchmark/README.md), ghi riêng thời gian producer, thời gian Spark batch, row counts và peak resource usage. So sánh cùng dataset, Docker resource allocation và cấu hình partitions.

## 7. Persistence và troubleshooting

```powershell
docker compose ps
docker compose logs --tail=100 <service>
docker compose config --quiet
```

`docker compose down` giữ dữ liệu. **Không chạy `docker compose down -v`** trừ khi chủ động xóa Kafka, PostgreSQL, RustFS, Doris, Superset home và checkpoint volumes. PostgreSQL legacy cold/Superset metadata nếu có vẫn được giữ lại nhưng không còn được pipeline mới sử dụng; không có migration/xóa dữ liệu tự động.

## Cấu trúc chính

```text
ingestion/                         Python Kafka producer
pipelines/hot/                     Speed layer and PostgreSQL sink
pipelines/cold/                    Raw Parquet and Doris batch ETL
infrastructure/postgres/           HOT schema and preserving migration
infrastructure/doris/              Doris FE/BE, OLAP schema and init
infrastructure/superset/           Superset and dual datasource setup
infrastructure/prometheus/         Prometheus scrape configuration
scripts/test_pipeline.ps1          Isolated pipeline smoke test
benchmark/                          Repeatable benchmark runbook
docs/                               Architecture, deployment and team split
```
