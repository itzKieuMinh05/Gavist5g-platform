# Báo cáo nhánh HOT (Speed layer)

> **Cách dùng:** Đây là sườn cho phần báo cáo môn học về nhánh xử lý thời gian gần thực. Các đoạn trong dấu `[ ... ]` cần thay bằng thông tin của nhóm. Các bảng benchmark bên dưới lấy từ các file `benchmark/results/hot_path_*.json` hiện có trong repository; chỉ giữ lại khi nhóm xác nhận máy chạy và cấu hình trong phần môi trường là đúng với lần demo/báo cáo.

## 1. Thông tin chung

| Mục | Nội dung |
|---|---|
| Tên học phần | [Tên môn học] |
| Đề tài | Nền tảng phân tích lưu lượng 5G theo kiến trúc Lambda |
| Phần báo cáo | Nhánh HOT / Speed layer |
| Nhóm thực hiện | [Tên thành viên, MSSV] |
| Thời điểm chạy thử | 26/11/2026 |
| Mục tiêu | Tiếp nhận sự kiện lưu lượng từ Kafka, tổng hợp theo cửa sổ 1 phút và cung cấp kết quả cho truy vấn/dashboard gần thời gian thực. |

## 2. Bài toán và mục tiêu của nhánh HOT

Dữ liệu lưu lượng 5G được phát lại từ các file CSV vào Kafka. Nhánh HOT tiêu thụ cùng topic Kafka với nhánh COLD nhưng dùng checkpoint độc lập. Nhánh này không lưu từng sự kiện để phân tích lịch sử sâu; thay vào đó, nó tổng hợp nhanh theo cửa sổ thời gian một phút và ghi kết quả vào PostgreSQL. Dashboard Grafana/Superset có thể truy vấn PostgreSQL để xem lưu lượng, độ trễ RTT và số sự kiện theo dịch vụ, vị trí, giao thức, loại kết nối và nhà mạng.

Mục tiêu đánh giá:

1. Xác minh dữ liệu đi xuyên suốt từ Kafka đến PostgreSQL.
2. Đo độ trễ từ lúc producer bắt đầu gửi đến khi dữ liệu đầu tiên xuất hiện.
3. Đo thông lượng đầu cuối khi tăng số lượng sự kiện.
4. Kiểm tra khả năng ổn định: service health, restart/OOM, tỷ lệ sự kiện được tổng hợp, và độ dài micro-batch.
5. Xác định giới hạn hiện tại và hướng cải tiến.

## 3. Kiến trúc và luồng dữ liệu

```mermaid
flowchart LR
    CSV[CSV traffic data] --> P[Python producer]
    P -->|JSON + event_id| K[(Kafka: gavist5g_traffic)]
    K --> S[Spark Structured Streaming<br/>hot-stream]
    S -->|parse, validate, deduplicate<br/>watermark 2 minutes| A[Aggregate event-time window 1 minute]
    A -->|upsert| PG[(PostgreSQL<br/>hot.traffic_minute_agg)]
    PG --> G[Grafana / Superset]
    S --> CP[(Spark checkpoint)]
    M[Prometheus + exporters] --> G
```

Diễn giải xử lý:

- Producer chuẩn hóa dữ liệu CSV, tạo `event_id` xác định theo file nguồn và số thứ tự dòng, rồi gửi event vào Kafka.
- `hot-stream` đọc topic Kafka, dùng Kafka key làm `event_id` (hoặc topic/partition/offset khi thiếu key), parse JSON và loại event không hợp lệ.
- Stream khử trùng lặp event ID trong phạm vi watermark 2 phút, sau đó tổng hợp theo event-time window 1 phút.
- Khoá chính của PostgreSQL gồm `window_start` và các chiều phân tích. Vì vậy lần ghi lại cùng aggregate sẽ cập nhật thay vì tạo dòng trùng.
- Spark checkpoint lưu tiến độ đọc Kafka để stream có thể tiếp tục sau khi restart.

## 4. Thiết kế dữ liệu HOT

**Bảng đích:** `hot.traffic_minute_agg`.

| Nhóm cột | Nội dung |
|---|---|
| Thời gian | `window_start`, `window_end` |
| Chiều phân tích | `dataset_scope`, `service_category`, `service_type`, `country`, `region`, `city`, `protocol`, `connection`, `org` |
| Chỉ số | `traffic_bytes`, `avg_rtt_ms`, `event_count` |
| Khoá chính | `window_start` kết hợp toàn bộ chiều phân tích |

Công thức tổng hợp cho mỗi nhóm chiều dữ liệu trong một cửa sổ một phút:

\[
TrafficBytes = \sum traffic\_volume
\]

\[
AvgRTT = \frac{\sum latency\_ms}{number\ of\ valid\ latency\ values}
\]

\[
EventCount = count(*)
\]

## 5. Môi trường thí nghiệm

Điền hoặc kiểm tra lại các thông tin này trước khi nộp báo cáo.

| Thành phần | Cấu hình dùng trong benchmark hiện có |
|---|---|
| Hệ điều hành / máy chạy | [Điền CPU, RAM, hệ điều hành] |
| Docker | Docker Desktop, Linux containers; tham chiếu README là 12 CPU và 7,6 GiB RAM cấp cho Docker |
| Kafka | 1 broker, 3 partitions, retention 24 giờ |
| Spark HOT | Structured Streaming; trigger 10 giây; driver 768 MiB; executor 512 MiB; tối đa 1 core |
| Xử lý event-time | Window 1 phút, watermark 2 phút |
| Sink | PostgreSQL, upsert theo khoá aggregate |
| Dataset | [Số CSV / số record chính thức dùng để báo cáo] |
| Cách chạy | `powershell -ExecutionPolicy Bypass -File .\scripts\run_hot_path_with_monitoring.ps1 -CleanStart -Limit <N>` |

**Nguyên tắc thực nghiệm:** chạy ít nhất 3 lần cho mỗi mức tải trên cùng máy, cùng Docker CPU/RAM, không chạy tải nặng khác. Báo cáo median thay vì chọn lần chạy đẹp nhất.

## 6. Chỉ số đánh giá

| Chỉ số | Cách hiểu | Mục đích |
|---|---|---|
| Records published | Số record producer được Kafka xác nhận | Xác định đầu vào |
| Time to first row | Thời gian đến aggregate đầu tiên ở PostgreSQL | Độ trễ ban đầu |
| Time to 95% / completion | Thời gian phần lớn dữ liệu được tổng hợp | Độ trễ đầu cuối |
| End-to-end throughput | Event được tổng hợp / thời gian hoàn tất | Khả năng chịu tải |
| Captured events (%) | Tỷ lệ event thấy được trong PostgreSQL | Kiểm tra tính đầy đủ |
| Spark max trigger | Thời gian micro-batch dài nhất | Kiểm tra stream có theo kịp trigger hay không |
| Peak memory | Bộ nhớ đỉnh container `hot-stream` | Đánh giá nguy cơ OOM |
| PostgreSQL query latency | Median/max `EXPLAIN ANALYZE` cho các truy vấn dashboard | Khả năng phục vụ truy vấn |

> **Lưu ý quan trọng:** `captured events` dưới 100% ở tải nhỏ không đồng nghĩa mất dữ liệu. Khi stream dùng output mode `append`, các cửa sổ mới nhất chỉ được xuất khi watermark 2 phút đi qua; event ở cửa sổ chưa đóng chưa xuất hiện tại thời điểm script dừng đo.

## 7. Kết quả benchmark đã có

Bảng sau tổng hợp **median** các file benchmark hiện có. Cấu hình và dataset phải được ghi cùng kết quả để so sánh có ý nghĩa.

| Số record gửi | Số lần chạy | Captured (%) | Dòng đầu tiên (s) | Hoàn tất / 95% (s) | Throughput (events/s) | Max micro-batch (ms) | Peak memory HOT (MiB) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 2.000 | 2 | 87,95 | 24,11 | 24,11 | 73,51 | 8.589 | 516,8 |
| 10.000 | 13 | 92,55 | 28,69 | 31,76 | 291,40 | 10.504 | 532,0 |
| 50.000 | 4 | 99,49 | 55,12 | 72,41 | 712,56 | 20.081 | 545,5 |
| 100.000 | 6 | 99,75 | 44,03 | 90,32 | 1.104,97 | 16.727 | 572,1 |
| 200.000 | 2 | 99,96 | 46,35 | 119,52 | 1.684,17 | 18.456 | 580,2 |

Ví dụ diễn giải có thể dùng trong báo cáo:

> Khi tăng tải từ 2.000 lên 200.000 record, thông lượng đầu cuối tăng từ khoảng 73,51 lên 1.684,17 events/s. Điều này cho thấy chi phí khởi động và điều phối của Spark ảnh hưởng rõ ở tải nhỏ. Tuy nhiên, micro-batch lớn nhất ở các mức từ 10.000 record trở lên xấp xỉ hoặc vượt quá trigger 10 giây. Đặc biệt ở 50.000–200.000 record, thời gian batch có thể đạt 16–20 giây theo median; vì thế stream chưa luôn theo kịp tốc độ trigger tại tải cao. Bộ nhớ đỉnh của `hot-stream` tăng từ khoảng 517 lên 580 MiB và vẫn dưới giới hạn 768 MiB, nhưng biên an toàn không lớn.

### Kết quả chi tiết của một lần chạy 200.000 record

File tham chiếu: `benchmark/results/hot_path_20261126_201441.json`.

| Chỉ số | Giá trị |
|---|---:|
| Producer rate | 1.757,31 records/s |
| End-to-end throughput | 1.545,39 events/s |
| Time to first row | 64,55 s |
| Time to 95% / completion | 129,37 s |
| Captured | 99,96% |
| Spark micro-batches có dữ liệu | 9 |
| Spark average trigger | 8.007 ms |
| Spark maximum trigger | 25.495 ms |
| Peak memory `hot-stream` | 583,4 MiB trên giới hạn 768 MiB |
| PostgreSQL: `count_all` | median 1,03 ms |
| PostgreSQL: `traffic_by_minute` | median 3,03 ms |
| PostgreSQL: `top_countries` | median 2,57 ms |

## 8. Biểu đồ nên đưa vào báo cáo

Không cần đưa quá nhiều biểu đồ. Bốn biểu đồ dưới đây đủ để kể câu chuyện kỹ thuật rõ ràng.

1. **Sơ đồ kiến trúc HOT** — dùng sơ đồ ở Mục 3. Đây là biểu đồ bắt buộc để giải thích vai trò của Kafka, Spark, PostgreSQL, checkpoint và dashboard.
2. **Biểu đồ cột hoặc đường: số record gửi và throughput đầu cuối** — trục X: 2k, 10k, 50k, 100k, 200k; trục Y: events/s. Cho thấy throughput tăng theo batch size nhưng có giới hạn.
3. **Biểu đồ đường: số record gửi và thời gian hoàn tất / T95** — trục Y: giây. Nên vẽ hai series `time to first row` và `time to completion`; qua đó tách được độ trễ khởi động với thời gian xử lý tải lớn.
4. **Biểu đồ cột: max micro-batch so với ngưỡng trigger 10 giây** — thêm đường ngang 10.000 ms. Đây là biểu đồ quan trọng nhất để chứng minh điểm nghẽn ở tải cao.

Có thể bổ sung một biểu đồ nếu còn chỗ:

5. **Peak memory theo mức tải** — trục Y: MiB, thêm đường giới hạn 768 MiB. Biểu đồ này cho thấy hệ thống chưa OOM nhưng cần tối ưu/tăng tài nguyên trước khi nâng tải.

Không nên vẽ biểu đồ `Captured (%)` mà không có ghi chú watermark; người đọc có thể hiểu nhầm 87,95% là mất dữ liệu. Nếu dùng, ghi rõ đây là snapshot khi các window cuối chưa đóng.

### Dữ liệu CSV để vẽ biểu đồ

Sao chép bảng sau sang Excel/Google Sheets:

```csv
records,runs,captured_pct,first_row_s,completion_s,throughput_events_per_s,max_trigger_ms,peak_hot_memory_mib
2000,2,87.95,24.11,24.11,73.51,8589,516.8
10000,13,92.55,28.69,31.76,291.40,10504,532.0
50000,4,99.49,55.12,72.41,712.56,20081,545.5
100000,6,99.75,44.03,90.32,1104.97,16727,572.1
200000,2,99.96,46.35,119.52,1684.17,18456,580.2
```

## 9. Kiểm thử tính đúng đắn và vận hành

Trong mỗi lần chạy benchmark, script đã kiểm tra:

- PostgreSQL, Kafka, Spark master/worker, Grafana và Prometheus hoạt động bình thường.
- `hot-stream` không restart và không bị OOM-kill.
- Kafka topic tăng đúng bằng số record producer báo đã publish.
- Aggregate PostgreSQL có event được tổng hợp; phần chênh lệch được đối chiếu với watermark.
- Datasource PostgreSQL và Prometheus trong Grafana có thể truy cập.
- Thời gian micro-batch được so với trigger 10 giây.
- Các truy vấn PostgreSQL cơ bản được đo bằng `EXPLAIN ANALYZE`.

Một đoạn kết quả mẫu:

> Ở lần chạy 200.000 record tham chiếu, toàn bộ dịch vụ cốt lõi đều healthy, `hot-stream` không restart hay OOM, và Kafka ghi nhận đúng 200.000 record. PostgreSQL nhận aggregate cho 199.920 event (99,96%); phần chênh lệch thuộc các cửa sổ vẫn mở phía sau watermark. Tuy vậy, batch dài nhất 25,495 giây, vượt trigger 10 giây, nên đây là cảnh báo về khả năng tích backlog khi tải tiếp tục tăng.

## 10. Hạn chế hiện tại và hướng cải tiến

| Hạn chế quan sát được | Ảnh hưởng | Hướng xử lý đề xuất |
|---|---|---|
| `append` chỉ xuất window sau watermark 2 phút | Dashboard không phản ánh ngay cửa sổ đang diễn ra | Dùng `update` mode với upsert nếu chấp nhận số liệu tạm thời được cập nhật dần |
| Max micro-batch vượt trigger 10 giây ở tải cao | Có thể hình thành backlog | Tăng core/executor sau khi benchmark lại; tối ưu sink PostgreSQL |
| Sink kéo dữ liệu về driver rồi upsert theo nhóm | Driver và một kết nối PostgreSQL có thể thành nút thắt | Dùng staging table, `COPY`/bulk load và upsert theo lô |
| Dedup chỉ trong watermark horizon | Event cùng ID đến muộn có thể bị đếm lại | Bổ sung idempotency/dedup bền vững nếu nghiệp vụ có retry hoặc replay |
| Event invalid bị loại khỏi HOT | Khó điều tra chất lượng dữ liệu | Gửi DLQ/quarantine và xuất metric theo lý do lỗi |
| Một Kafka broker, không TLS/SASL | Chỉ phù hợp môi trường học tập/local | Replication, authentication, TLS và quản lý secret cho production |

## 11. Kết luận mẫu

> Nhánh HOT đã đáp ứng mục tiêu xây dựng một speed layer cho dữ liệu lưu lượng 5G: dữ liệu được phát vào Kafka, xử lý bằng Spark Structured Streaming theo event time và tổng hợp vào PostgreSQL để dashboard truy vấn. Các lần benchmark cho thấy hệ thống xử lý được đến 200.000 record với thông lượng median khoảng 1.684 events/s và bộ nhớ đỉnh khoảng 580 MiB, không ghi nhận restart hoặc OOM trong các lần chạy tham chiếu. PostgreSQL trả lời các truy vấn aggregate thử nghiệm ở mức vài mili-giây trên dữ liệu benchmark.
>
> Tuy nhiên, ở tải lớn, thời gian micro-batch có thể vượt trigger 10 giây; đồng thời watermark làm dashboard chậm tối thiểu khoảng hai phút khi dùng append mode. Vì vậy, hướng phát triển tiếp theo là tối ưu sink PostgreSQL, theo dõi stream lag/watermark bằng alert, đưa dữ liệu lỗi vào DLQ và cải thiện cơ chế rebuild/deduplication cho các tình huống replay. Các điểm này giúp hệ thống tiến gần hơn từ mô hình học tập sang mô hình có thể vận hành ổn định.

## Phụ lục A — Lệnh tái lập benchmark

```powershell
# Chạy từ thư mục gốc project. Lưu ý: -CleanStart sẽ hỏi xác nhận
# trước khi xóa Docker volumes của project.
powershell -ExecutionPolicy Bypass -File .\scripts\run_hot_path_with_monitoring.ps1 -CleanStart -Limit 10000

# Kiểm tra monitoring trên stack đã chạy, không gửi thêm dữ liệu.
powershell -ExecutionPolicy Bypass -File .\scripts\run_hot_path_with_monitoring.ps1 -MonitoringOnly
```

Kết quả được tạo ở `benchmark/results/hot_path_<timestamp>.json` và `benchmark/results/hot_path_results.csv`.

## Phụ lục B — Hình ảnh nên chụp khi demo

1. Docker Compose hoặc script báo các service HOT healthy.
2. Kafka UI thể hiện topic `gavist5g_traffic` và partition/offset.
3. Spark UI thể hiện streaming query và micro-batch.
4. Grafana dashboard có dữ liệu từ PostgreSQL.
5. Bảng PostgreSQL với `window_start`, `service_type`, `traffic_bytes`, `avg_rtt_ms`, `event_count`.

Mỗi ảnh cần có chú thích một câu: ảnh này chứng minh thành phần nào hoạt động và chỉ số nào đáng chú ý.
