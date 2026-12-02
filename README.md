# Nền tảng phân tích lưu lượng 5G GAVIST

> Nền tảng phân tích luồng dữ liệu và dữ liệu lịch sử về lưu lượng 5G, được xây dựng theo Lambda Architecture.

Nền tảng phát lại dữ liệu lưu lượng từ CSV qua Apache Kafka, sau đó xử lý luồng dữ liệu theo hai nhánh độc lập:

- **Speed layer (lớp xử lý nhanh):** Spark Structured Streaming ghi dữ liệu tổng hợp gần thời gian thực vào PostgreSQL.
- **Batch layer (lớp xử lý theo lô):** Spark Structured Streaming lưu sự kiện thô và Kafka lineage dưới dạng Parquet trong RustFS. Spark batch đọc các file raw chưa được commit, lưu detail fact và các bảng tổng hợp lịch sử trong Apache Doris.
- **Dashboard và giám sát:** Apache Superset truy vấn PostgreSQL và Doris. Prometheus thu thập metrics của dịch vụ để Grafana hiển thị.

PostgreSQL lưu dữ liệu HOT; RustFS lưu Parquet thô và đã xử lý; Doris phục vụ phân tích OLAP trên dữ liệu lịch sử. Metadata của Superset hiện dùng SQLite trên Docker volume bền vững, phù hợp cho một instance môi trường phát triển. Với production hoặc nhiều instance Superset, nên dùng một metadata database riêng.

### Đây là Data Warehouse hay Lakehouse?

Project hiện tại là kiến trúc kết hợp **data lake và data warehouse** theo Lambda Architecture, chưa phải lakehouse:

- **RustFS + Parquet** là lớp lưu trữ dạng data lake: giữ sự kiện thô có Kafka lineage và dữ liệu Parquet đã xử lý, hỗ trợ replay, backfill và xử lý batch.
- **Apache Doris** là data warehouse/OLAP: lưu detail fact theo `event_id` cùng các bảng tổng hợp hourly, daily và service.
- **PostgreSQL** phục vụ các aggregate HOT gần thời gian thực.

Parquet chỉ là định dạng file dạng cột, không tự nó biến hệ thống thành lakehouse. Lakehouse thường bổ sung định dạng bảng và metadata/catalog như Iceberg, Delta Lake hoặc Hudi để quản lý schema, snapshot/transaction và truy vấn bảng trên object storage. Các thành phần đó hiện chưa được triển khai trong project. RustFS được dùng vì cung cấp object storage tương thích S3 để lưu Parquet bền vững, tách raw history khỏi thời hạn lưu Kafka và làm nguồn cho batch/backfill.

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
- Khuyến nghị 16 GB RAM cho cấu hình chạy đồng thời pipeline, dashboard và monitoring, trong đó Docker được cấp khoảng 12–14 GB. Máy 8 GB có thể [chạy demo và nạp dữ liệu theo từng pha](#chạy-trên-máy-8-gb-ram).
- Các file CSV mặc định nằm trong thư mục `data/` của project và được mount vào container tại `/data`.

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

### 3. Build image và khởi động các dịch vụ nền để nạp dữ liệu

Nếu dùng máy 8 GB RAM, chuyển sang [quy trình chạy từng pha](#chạy-trên-máy-8-gb-ram) sau khi cấu hình `.env.credentials`.

```powershell
docker compose config --quiet
docker compose --profile tools --profile jobs build
docker compose up -d kafka rustfs spark-master spark-worker
```

Lệnh `build` build các image tùy chỉnh của project, bao gồm Spark, Doris, Superset và producer. Lệnh `up` ở bước này chỉ khởi động Kafka, RustFS và Spark cần cho quá trình ingest. Chưa dùng `docker compose up -d` toàn bộ stack ở bước này vì lệnh đó cũng khởi động `cold-raw-stream` trước phần hướng dẫn nạp CSV bên dưới. Nếu dataset nằm ở thư mục khác, cập nhật bind mount `./data` của service `data-producer` trong `docker-compose.yml`.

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

### Kiểm thử riêng (tùy chọn)

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\test_pipeline.ps1
```

Script khởi động các dịch vụ nền cần thiết và chạy hai nhánh HOT/COLD bằng các job Spark hữu hạn. Sáu bản ghi mẫu đi vào các bảng test có hậu tố riêng. Dùng quy trình nạp CSV bên dưới để chuẩn bị các bảng chính cho dashboard.

## Chạy trên máy 8 GB RAM

Mở Docker Desktop và chạy các lệnh PowerShell từ thư mục gốc project sau khi thiết lập `.env.credentials`. Chọn từng nhóm dịch vụ theo pha để dành RAM cho công việc đang làm.

### Demo pipeline với sáu sự kiện

Đặt dataset vào `data/` sao cho có file `data/Global/Video Streaming/YouTubeTampereAgg.csv`. Nếu trước đó đã bật toàn bộ stack, dừng dashboard, monitoring và các job stream liên tục trước khi demo.

```powershell
docker compose --profile tools stop superset grafana prometheus kafka-exporter node-exporter cadvisor kafka-ui hot-stream cold-raw-stream spark-worker
docker compose --parallel 1 build spark-master doris-fe doris-be
powershell -ExecutionPolicy Bypass -File .\scripts\test_pipeline.ps1
```

Kết quả mong đợi là `PASS: HOT=6, hourly=6, daily=6, service=6`. Dùng pha 1 bên dưới nếu cần dữ liệu trong các bảng Doris chính để làm giao diện hoặc chạy phân tích.

### Pha 1. Nạp một lô tối đa 5.000 sự kiện vào Doris

Luồng COLD đi từ CSV qua Kafka, rồi Spark ghi Parquet thô vào RustFS. Job Spark batch đọc Parquet để nạp bảng dữ kiện và làm mới các bảng tổng hợp trong Doris. Chạy lần lượt từng khối lệnh sau và chỉ chuyển bước khi lệnh trước hoàn tất thành công.

**Nạp CSV vào Kafka và chờ Spark ghi raw Parquet.** Lệnh `--once` xử lý backlog có sẵn rồi tự thoát. Ví dụ dùng file YouTube của demo và checkpoint của luồng COLD chính.

```powershell
docker compose --profile tools stop superset grafana prometheus kafka-exporter node-exporter cadvisor kafka-ui hot-stream cold-raw-stream postgres spark-worker spark-master doris-be doris-fe
docker compose --profile tools --parallel 1 build spark-master data-producer
docker compose up -d --wait kafka rustfs
docker compose run --rm -T kafka-init
docker compose run --rm -T rustfs-init
docker compose --profile tools run --rm -T --no-deps -e "DATASET_DIR=/data/Global/Video Streaming/YouTubeTampereAgg.csv" data-producer producer.py --limit 5000
docker compose --profile jobs run --rm -T --no-deps cold-raw-test /opt/spark/bin/spark-submit --master 'local[1]' --driver-memory 512m /opt/spark-apps/cold/raw_stream.py --once --checkpoint /tmp/spark-checkpoints/cold-raw-v1
```

**Ghi vào Doris.** Sau khi job raw thoát thành công, dừng Kafka và chạy batch local. Batch cần Doris và RustFS.

```powershell
docker compose stop kafka
docker compose --parallel 1 build doris-fe doris-be
docker compose up -d --wait rustfs doris-fe doris-be
docker compose run --rm -T doris-init
docker compose --profile jobs run --rm -T --no-deps cold-batch /opt/spark/bin/spark-submit --master 'local[1]' --driver-memory 512m /opt/spark-apps/cold/batch_to_warehouse.py
```

Chờ dòng `Committed ... valid=..., quarantined=..., files=...`. Nếu job báo `No unprocessed raw files.`, các file hiện có đã được xử lý. Kiểm tra bảng chính trong Doris với cấu hình mặc định sau.

```powershell
docker compose --profile tools run --rm -T --no-deps doris-client --host=doris-fe --port=9030 --user=gavist5g --database=gavist5g_warehouse --execute "SELECT COUNT(*) AS event_count, MIN(event_time) AS first_event, MAX(event_time) AS last_event FROM traffic_event_fact"
```

Thay user và database nếu cấu hình cục bộ khác mặc định. `--limit 5000` giới hạn số bản ghi gửi trong lần chạy producer. Số hàng trong fact có thể khác 5.000 do dữ liệu có sẵn, bản ghi không hợp lệ hoặc sự kiện phát lại trùng `event_id`. Đây là lô khởi đầu để dựng dashboard và thử thuật toán. Khi cần thêm dữ liệu hoặc phân tích nhiều loại lưu lượng, chọn thêm file CSV và chạy lại pha 1.

### Pha 2. Bật riêng Superset và làm phân tích AI

Sau khi xác nhận có dữ liệu trong Doris, dừng các dịch vụ ingest và bật Superset.

```powershell
docker compose --profile tools stop hot-stream cold-raw-stream kafka kafka-ui spark-worker spark-master rustfs grafana prometheus kafka-exporter node-exporter cadvisor
docker compose build superset-init
docker compose up -d --wait superset
docker compose ps superset doris-fe doris-be postgres
```

Compose hiện tự bật PostgreSQL, Doris và các service khởi tạo mà Superset phụ thuộc. Dữ liệu Doris và metadata Superset vẫn nằm trong named volumes khi dừng container. Giữ các volume đó để tiếp tục công việc ở lần sau.

1. Mở [Superset](http://localhost:8085), đăng nhập bằng thông tin quản trị trong `.env.credentials` và chọn datasource **GAVIST 5G COLD Apache Doris**.
2. Dùng `traffic_hourly`, `traffic_daily` và `service_summary` để dựng biểu đồ lịch sử. Dùng `traffic_event_fact` nếu cần truy vấn đến từng sự kiện.
3. Chạy thuật toán trong Python hoặc notebook riêng. Từ Windows, kết nối Doris bằng giao thức MySQL qua `localhost:9030` và đọc các cột phù hợp từ `traffic_event_fact` hoặc bảng tổng hợp theo giờ. Ví dụ, dùng `event_time`, `traffic_bytes` và `latency_ms` để tìm các giờ có độ trễ bất thường.
4. Để hiển thị kết quả AI, tạo bảng kết quả riêng trong Doris với quyền phù hợp, ghi kết quả từ Python, rồi đăng ký bảng đó làm dataset Superset. Ví dụ, lưu mốc thời gian, nhóm dịch vụ, điểm bất thường và phiên bản mô hình để vẽ cùng biểu đồ RTT.

Nếu chuyển từ Superset sang xem riêng dashboard Grafana và số liệu Prometheus, dừng Superset và Doris để giảm tải. Prometheus chỉ có số liệu từ những dịch vụ và exporter đang chạy.

```powershell
docker compose stop superset doris-be doris-fe
docker compose up -d grafana prometheus
```

Mở [Grafana](http://localhost:3000). Dashboard HOT đọc dữ liệu đã lưu trong PostgreSQL. Muốn HOT cập nhật trực tiếp, cần chạy thêm pipeline HOT.

Nếu chỉ cần kiểm thử nhánh HOT (Kafka -> Spark -> PostgreSQL -> Grafana) mà không chạy COLD, dùng các script trong mục [Kiểm thử HOT path, giám sát và benchmark](#kiểm-thử-hot-path-giám-sát-và-benchmark).

## Nạp CSV qua Kafka, COLD raw và data warehouse

Thực hiện lần lượt các bước sau từ thư mục gốc project. Lần lượt này bắt đầu `cold-raw-stream` sau khi producer đã gửi dữ liệu; Kafka giữ message trong retention đã cấu hình để consumer có thể đọc từ đầu. Không để quá lâu trước khi khởi động stream. Nếu muốn consumer ghi RustFS đồng thời với lúc ingest, có thể khởi động `cold-raw-stream` trước producer; khi đó bỏ qua lệnh khởi động stream ở bước 2.

### 1. Phát các file CSV vào Kafka

Đặt các file CSV trong thư mục dataset được mount vào producer (mặc định `./data`), sau đó chạy:

```powershell
docker compose --profile tools run --rm data-producer
```

Producer gửi sự kiện vào topic `gavist5g_traffic`. Producer chuẩn hóa các trường như `Time`, `Length` và `ARTT` thành thời gian sự kiện, lưu lượng và RTT, đồng thời in số bản ghi đã phát. Nếu muốn phát một file cụ thể hoặc giới hạn số dòng để thử, có thể ghi đè `DATASET_DIR` và dùng tùy chọn `--limit` của producer.

Ví dụ phát riêng file `LOL8Agg.csv`:

```powershell
docker compose --profile tools run --rm -e "DATASET_DIR=/data/Local/Online Gaming/LOL/LOL8Agg.csv" data-producer
```

### 2. Khởi động consumer COLD raw

```powershell
docker compose up -d cold-raw-stream
docker compose ps cold-raw-stream
```

Compose sẽ khởi động các dependency cần thiết. `cold-raw-stream` đọc Kafka bằng checkpoint riêng và ghi raw Parquet cùng event ID/Kafka lineage vào `s3a://gavist5g/raw/traffic/`.

### 3. Chờ COLD raw bắt kịp Kafka

Theo dõi log của raw consumer:

```powershell
docker compose logs -f cold-raw-stream
```

Đợi Spark query đã xử lý hết backlog của lần replay trong Spark UI (`http://localhost:8088`) trước khi chạy batch. Không chỉ dựa vào việc producer kết thúc: producer gửi vào Kafka, còn consumer có thể vẫn đang ghi dữ liệu xuống RustFS.

### 4. Chạy batch để nạp aggregate vào Doris

Sau khi raw consumer bắt kịp Kafka, chạy:

```powershell
docker compose --profile jobs run --use-aliases --rm cold-batch
```

Batch job chỉ đọc các file Parquet mới trong `s3a://gavist5g/raw/traffic`. Sau khi ghi valid detail events vào bảng Doris `traffic_event_fact` (Unique Key `event_id`), job đọc lại fact table và làm mới các tổng hợp `traffic_hourly`, `traffic_daily` và `service_summary`. File processed được lưu theo `batch_id`; record không hợp lệ tiếp tục được giữ trong raw và được sao chép vào vùng `quarantine/`. Manifest trong `processed/lambda-v1/traffic/_manifests/` chỉ được ghi sau khi các bước Doris và Parquet hoàn tất, nên lần retry sẽ nạp lại những file chưa commit và upsert fact theo `event_id`.

Chỉ chạy một `cold-batch` tại một thời điểm. Doris không có transaction bao trùm cả fact và ba aggregate tables: lỗi giữa chừng có thể khiến dashboard tạm thời thấy các bảng aggregate chưa đồng nhất; chạy lại batch sẽ dựng lại aggregate từ fact table. Dữ liệu được giả định là append-only: phát lại cùng `event_id` phải giữ nguyên nội dung. Nếu sửa nội dung hoặc đổi dimension/thời gian của event cũ, cần quy trình rebuild aggregate được kiểm soát để loại bỏ grain cũ; không tự động xóa dữ liệu lịch sử.

Khi chuyển một Doris volume đã có dữ liệu từ phiên bản batch cũ sang mô hình fact này, hãy đối soát các aggregate cũ trước khi xem kết quả là chuẩn: job không xóa các aggregate key cũ không còn xuất hiện trong fact. Nếu cần loại bỏ chúng, thực hiện migration/rebuild riêng có backup và xác nhận rõ ràng; lệnh batch thông thường không truncate bảng.

### 5. Khởi động dashboard và toàn bộ service còn lại

```powershell
docker compose up -d
docker compose ps
```

Lệnh này khởi động HOT stream, Superset, Grafana, Prometheus và các exporter cùng những dịch vụ nền. HOT tự đọc Kafka theo checkpoint và ghi aggregate gần thời gian thực vào PostgreSQL. Với replay lịch sử tăng tốc, watermark có thể loại sự kiện cũ; sau khi COLD raw đã bắt kịp, dùng quy trình HOT backfill bên dưới nếu cần dựng lại đầy đủ lịch sử HOT.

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

## Kiểm thử HOT path, giám sát và benchmark

Thư mục `scripts/` có hai script PowerShell để chạy và đánh giá riêng nhánh HOT (Kafka -> `hot-stream` -> bảng PostgreSQL `hot.traffic_minute_agg` -> Grafana). Cả hai chỉ khởi động các dịch vụ HOT cần thiết, không chạy `cold-raw-stream` hay Doris, và tự tìm thư mục gốc project (thư mục chứa `docker-compose.yml`) nên có thể chạy từ bất kỳ thư mục nào trong project.

| Script | Mục đích |
|---|---|
| [`scripts/test_hot_path.ps1`](./scripts/test_hot_path.ps1) | Kiểm thử nhanh HOT path từ đầu đến cuối: khởi động dịch vụ, gửi dữ liệu mẫu, kiểm tra dữ liệu trong PostgreSQL và Grafana |
| [`scripts/run_hot_path_with_benchmark_and_monitoring.ps1`](./scripts/run_hot_path_with_benchmark_and_monitoring.ps1) | Chạy HOT path, đồng thời đo benchmark và thực hiện các kiểm tra giám sát; lưu kết quả vào `benchmark/results/` |

**Điều kiện:** Docker Desktop chạy Linux containers, đã tạo `.env.credentials` và đã build image (bước 3 của mục [Bắt đầu](#bắt-đầu)). Script đọc `POSTGRES_USER` và `POSTGRES_DB` từ `.env.credentials` (mặc định `gavist5g` và `gavist5g_warehouse`); script benchmark còn đọc `GRAFANA_ADMIN_USER` và `GRAFANA_ADMIN_PASSWORD`. Nếu tên biến hoặc giá trị khác, truyền qua các tham số `-PgUser`, `-PgDb`, `-GrafanaUser`, `-GrafanaPassword`. Các ví dụ dưới đây dùng `-ExecutionPolicy Bypass` để tránh việc PowerShell chặn script chưa ký.

Cả hai script không dừng dịch vụ sau khi chạy xong. Dùng `docker compose down` khi không cần nữa.

### Kiểm thử nhanh: `test_hot_path.ps1`

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\test_hot_path.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\test_hot_path.ps1 -Limit 5000
powershell -ExecutionPolicy Bypass -File .\scripts\test_hot_path.ps1 -SkipProducer
```

Script thực hiện lần lượt:

1. Kiểm tra Docker (Linux containers), file `.env.credentials` và `docker compose config`.
2. Khởi động `hot-stream` và `grafana` cùng các dependency (Kafka, Spark, PostgreSQL), chờ các dịch vụ `healthy` và kiểm tra `hot-stream` không bị OOM hoặc restart.
3. Gửi `--limit` bản ghi vào Kafka bằng `data-producer`.
4. Chờ cho đến khi số dòng trong `hot.traffic_minute_agg` ổn định.
5. In tổng số dòng, tóm tắt theo từng cửa sổ thời gian, một số dòng mẫu và tổng số sự kiện đã tổng hợp.
6. Kiểm tra Grafana và in khoảng thời gian UTC tuyệt đối để chọn trong time picker.

Script kết thúc với exit code `0` nếu đạt và `1` nếu có lỗi.

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `-Limit` | `2000` | Số bản ghi producer gửi (`--limit`) |
| `-TimeoutSeconds` | `120` | Thời gian tối đa chờ dữ liệu xuất hiện trong PostgreSQL |
| `-PgUser`, `-PgDb` | đọc từ `.env.credentials` | User và database PostgreSQL |
| `-SkipProducer` | tắt | Không gửi dữ liệu, chỉ kiểm tra dữ liệu đang có |
| `-CleanStart` | tắt | Chạy `docker compose down -v` trước khi test (hỏi xác nhận) |

> **Cảnh báo:** `-CleanStart` xóa vĩnh viễn toàn bộ named volume của project (Kafka, PostgreSQL, RustFS, Doris, Superset, Grafana/Prometheus và Spark checkpoint), giống cảnh báo ở mục [Dữ liệu bền vững và xử lý sự cố](#dữ-liệu-bền-vững-và-xử-lý-sự-cố). Không dùng nếu bạn đang giữ dữ liệu cần thiết.

**Vì sao cần `-CleanStart` khi chạy lại?** Producer luôn phát lại từ đầu dataset, nên `--limit 2000` lần thứ hai gửi đúng 2000 bản ghi cũ. Watermark của `hot-stream` đã vượt qua thời gian của các sự kiện này, nên chúng bị loại như dữ liệu đến muộn và không có dòng mới nào được ghi. Script sẽ cảnh báo khi gặp tình huống này. Để lặp lại bài test với cùng dữ liệu, dùng `-CleanStart`, hoặc dùng `-Limit` lớn hơn để có thêm sự kiện mới.

### Chạy kèm benchmark và giám sát: `run_hot_path_with_benchmark_and_monitoring.ps1`

```powershell
# Chạy sạch từ đầu (khuyến nghị cho benchmark)
powershell -ExecutionPolicy Bypass -File .\scripts\run_hot_path_with_benchmark_and_monitoring.ps1 -CleanStart

# Tăng tải
powershell -ExecutionPolicy Bypass -File .\scripts\run_hot_path_with_benchmark_and_monitoring.ps1 -CleanStart -Limit 10000

# Chỉ giám sát và đo truy vấn trên stack đang chạy, không gửi dữ liệu
powershell -ExecutionPolicy Bypass -File .\scripts\run_hot_path_with_benchmark_and_monitoring.ps1 -MonitoringOnly
```

Ngoài `hot-stream` và `grafana`, script khởi động thêm `prometheus`, `kafka-exporter` và `cadvisor` (khoảng 0,9 GB giới hạn bộ nhớ cho ba dịch vụ này). `node-exporter` không được khởi động.

**Kiểm tra giám sát**

| Kiểm tra | Nội dung | Mức |
|---|---|---|
| Sức khỏe dịch vụ | `postgres`, `kafka`, `spark-master`, `spark-worker`, `grafana`, `prometheus` phải `healthy`; `kafka-exporter`, `cadvisor` phải chạy | FAIL (dịch vụ lõi) / WARN (exporter) |
| `hot-stream` | Không restart và không bị OOM-kill trong lúc chạy | FAIL / WARN |
| Prometheus targets | Liệt kê target `up` và `down`; target của dịch vụ không chạy trong bài test (Doris, `node-exporter`, `cold-raw-stream`) được bỏ qua | WARN |
| Kafka offsets | Topic tăng đúng bằng số bản ghi producer báo (đọc trực tiếp từ kafka-exporter) | WARN |
| Captured events | Tỷ lệ bản ghi đã vào PostgreSQL; phần thiếu phải khớp với watermark | WARN nếu không giải thích được |
| Ghi PostgreSQL | Số insert và update trên `hot.traffic_minute_agg` | INFO |
| Spark theo kịp | Thời gian batch lớn nhất so với chu kỳ trigger (`-SparkTriggerSeconds`, mặc định 10 giây) | WARN |
| Bộ nhớ | Đỉnh bộ nhớ từ 85% giới hạn của container trở lên (nguy cơ OOM) | WARN |
| Grafana datasource | Health của datasource PostgreSQL và Prometheus qua Grafana API | WARN |

**Chỉ số benchmark**

| Nhóm | Chỉ số |
|---|---|
| Producer | Thời gian chạy (gồm thời gian khởi động container) và tốc độ bản ghi/giây |
| Độ trễ nạp | Thời gian đến dòng đầu tiên, đến 50% và 95% số sự kiện, đến khi hoàn tất (tính từ lúc producer bắt đầu); throughput end-to-end (sự kiện/giây) |
| Spark | Số micro-batch có dữ liệu, thời gian trigger trung bình và lớn nhất, tốc độ xử lý đỉnh (rows/giây), phân tích từ log `hot-stream` |
| Truy vấn PostgreSQL | 5 truy vấn mẫu; median và max của `-QueryRepeats` lần chạy (thời gian thực thi phía server qua `EXPLAIN ANALYZE`) và kích thước bảng |
| Tài nguyên | CPU và bộ nhớ đỉnh của từng container, lấy mẫu liên tục bằng `docker stats` chạy nền |

**Kết quả được lưu tại `benchmark/results/`:**

- `hot_path_<yyyyMMdd_HHmmss>.json`: toàn bộ chi tiết một lần chạy, gồm chỉ số, kiểm tra, truy vấn, tài nguyên đỉnh và các mẫu theo thời gian.
- `hot_path_results.csv`: mỗi lần chạy thêm một dòng để so sánh giữa các lần (không ghi dòng khi dùng `-MonitoringOnly`).
- Cuối lần chạy, script in sẵn một dòng bảng markdown để dán vào `benchmark/README.md`.

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `-Limit` | `2000` | Số bản ghi producer gửi (`--limit`) |
| `-CleanStart` | tắt | Chạy `docker compose down -v` trước (hỏi xác nhận; xóa toàn bộ volume như cảnh báo ở trên) |
| `-MonitoringOnly` | tắt | Chỉ chạy kiểm tra giám sát và đo truy vấn, không gửi dữ liệu |
| `-TimeoutSeconds` | `240` | Thời gian tối đa chờ dữ liệu |
| `-PollSeconds` | `1` | Chu kỳ truy vấn PostgreSQL khi đo độ trễ nạp |
| `-SettleSeconds` | `20` | Số giây không đổi để coi là đã nạp xong |
| `-QueryRepeats` | `5` | Số lần lặp mỗi truy vấn đo độ trễ |
| `-SparkTriggerSeconds` | `10` | Chu kỳ trigger để so sánh với thời gian batch (khớp `SPARK_PROCESSING_INTERVAL`) |
| `-WatermarkMinutes` | `2` | Watermark để giải thích phần sự kiện chưa được ghi (khớp `HOT_WATERMARK`) |
| `-PgUser`, `-PgDb` | đọc từ `.env.credentials` | User và database PostgreSQL |
| `-GrafanaUser`, `-GrafanaPassword` | đọc từ `.env.credentials` | Tài khoản Grafana để kiểm tra datasource |
| `-PrometheusUrl`, `-GrafanaUrl`, `-KafkaExporterUrl` | `http://localhost:9090`, `:3000`, `:9308` | Địa chỉ các dịch vụ giám sát |
| `-Topic` | `gavist5g_traffic` | Topic Kafka dùng để kiểm tra offset |

**Để benchmark đáng tin cậy:** giữ nguyên cấu hình CPU/RAM của Docker, không chạy tác vụ nặng khác, dùng `-CleanStart` cho mỗi lần chạy và lặp lại ít nhất ba lần rồi lấy median từ file CSV. Để xem khả năng mở rộng, chạy với `-Limit` 2000, 10000 và 50000.

### Đọc kết quả đúng cách

- **Tỷ lệ captured dưới 100% là bình thường.** Cửa sổ mới nhất chỉ được ghi sau khi watermark (`HOT_WATERMARK`, mặc định 2 phút) vượt qua, nên phần sự kiện cuối chưa xuất hiện trong PostgreSQL. Script so sánh cửa sổ mới nhất đã ghi với watermark; chỉ cảnh báo khi khoảng thiếu không khớp.
- **Với một micro-batch duy nhất, các mốc 50%, 95% và hoàn tất bằng nhau.** Khi đó throughput end-to-end chủ yếu phản ánh độ trễ cố định (chu kỳ trigger cộng thời gian batch), không phải năng lực xử lý. Hãy dùng số liệu Spark (thời gian trigger, rows/giây) hoặc tăng `-Limit` để có nhiều batch.
- **Cảnh báo `spark-keeps-up` chỉ đáng tin khi có nhiều batch.** Batch đầu tiên sau khi khởi động lạnh có thể vượt 10 giây mà stream vẫn theo kịp. Stream chỉ thật sự bị tụt khi thời gian batch liên tục vượt chu kỳ trigger.
- **Độ trễ truy vấn dưới một mili giây là bình thường với bảng nhỏ.** Dùng `-Limit` lớn hơn để các số liệu này có ý nghĩa.
- **Không có consumer-group lag cho HOT.** Spark Structured Streaming lưu offset trong checkpoint thay vì commit vào consumer group Kafka, nên kafka-exporter không báo lag cho `hot-stream`. Script kiểm tra số bản ghi trong topic và tốc độ xử lý của Spark thay thế.
- **Time picker của Grafana.** Dữ liệu mang timestamp lịch sử của dataset, nên chọn khoảng thời gian tuyệt đối theo múi giờ UTC (script in sẵn khoảng này); mặc định "Last 6 hours" sẽ không hiển thị dữ liệu.

Kết quả tham chiếu với `-CleanStart -Limit 2000` trên dataset mặc định (máy 12 CPU, 7,6 GiB RAM cấp cho Docker): 183 dòng và 1.759 sự kiện trong `hot.traffic_minute_agg` (87,95% số bản ghi đã gửi, phần còn lại nằm trong các cửa sổ chưa đóng), 183 insert và 0 update, topic Kafka tăng đúng 2.000 bản ghi, `hot-stream` dùng đỉnh khoảng 516 MiB trên giới hạn 768 MiB. Các chỉ số thời gian dao động giữa các lần chạy, nên hãy lấy median của nhiều lần.

### Kiểm tra thủ công từng bước

Nếu muốn tự chạy từng bước thay vì dùng script:

```powershell
docker compose up -d hot-stream grafana
docker compose logs --tail=80 hot-stream
docker compose --profile tools run --rm data-producer producer.py --limit 2000
docker compose exec postgres psql -U gavist5g -d gavist5g_warehouse -c "SELECT count(*) FROM hot.traffic_minute_agg;"
docker compose exec postgres psql -U gavist5g -d gavist5g_warehouse -c "SELECT window_start, count(*) AS rows, sum(event_count) AS events FROM hot.traffic_minute_agg GROUP BY 1 ORDER BY 1;"
```

Khi truyền tham số cho producer, ghi rõ `producer.py` vì lệnh mặc định của service là `[producer.py]` và sẽ bị thay thế. Sau khi có dữ liệu, mở Grafana tại `http://localhost:3000`, kiểm tra datasource PostgreSQL ở **Connections > Data sources** rồi chọn khoảng thời gian tuyệt đối khớp với dữ liệu.

## Benchmark

Thực hiện theo hướng dẫn tại [`benchmark/README.md`](./benchmark/README.md). Để kết quả có thể so sánh, hãy dùng cùng dataset và cùng cấu hình tài nguyên Docker; ghi lại thời gian chạy producer, thời gian Spark batch, số dòng và mức sử dụng tài nguyên cao nhất.

Với nhánh HOT, script [`scripts/run_hot_path_with_benchmark_and_monitoring.ps1`](./scripts/run_hot_path_with_benchmark_and_monitoring.ps1) tự động đo các chỉ số này và lưu vào `benchmark/results/` (xem [Kiểm thử HOT path, giám sát và benchmark](#kiểm-thử-hot-path-giám-sát-và-benchmark)).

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
scripts/test_hot_path.ps1          Kiểm thử nhanh nhánh HOT
scripts/run_hot_path_with_benchmark_and_monitoring.ps1
                                   Chạy HOT path kèm benchmark và giám sát
benchmark/                         Hướng dẫn benchmark
benchmark/results/                 Kết quả benchmark tự động (JSON, CSV)
docs/                              Tài liệu kiến trúc và triển khai
docker-compose.yml                 Dịch vụ, profile và persistent volume
.env.credentials.example           File mẫu thông tin xác thực cục bộ
```
