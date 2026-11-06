# Rà soát và phân công công việc pipeline — nhóm 4 người

## Mục tiêu

Trong 3–4 tuần, hoàn thiện luồng end-to-end có thể chạy demo, đối soát và đo hiệu năng:

```text
CSV -> Producer -> Kafka
                   ├─ HOT: Spark Structured Streaming -> PostgreSQL -> Superset
                   └─ COLD: Spark raw -> RustFS/Parquet -> Spark batch -> Doris -> Superset
Prometheus -> metrics dịch vụ -> Grafana
```

Mục tiêu ban đầu của HOT là p95 publish-to-query không quá 5 phút trong một cấu hình tải được ghi nhận. Đây là mục tiêu cần đo, không phải kết quả đã xác nhận. Benchmark trước để lấy baseline; chỉ đề xuất ngưỡng throughput sau khi có số liệu.

## Rà soát hiện trạng repo

### Đã có

- Docker Compose khởi tạo Kafka, Spark master/worker, hai Spark streaming consumer, PostgreSQL, RustFS, Doris, Superset, Prometheus, Grafana và exporters.
- Producer phát lại CSV với Kafka key/event ID xác định; hai consumer HOT/COLD có checkpoint riêng.
- HOT tạo aggregate theo cửa sổ phút và upsert PostgreSQL; có backfill từ raw Parquet.
- COLD lưu raw có Kafka lineage vào Parquet, chạy batch tạo processed Parquet và ba bảng Doris: hourly, daily, service summary.
- Superset tự đăng ký datasource PostgreSQL và Doris; Grafana đã provisioning datasource và có dashboard traffic.
- Có benchmark runbook và script smoke test cô lập topic, bảng và prefix.

### Khoảng trống có bằng chứng trong mã hiện tại

1. **Kiểm thử còn mỏng:** hiện có hai unit test cho producer; smoke test end-to-end phát sáu bản ghi. Chưa thấy bộ kiểm thử tự động tương đương cho HOT/COLD, lỗi/retry và đối soát sau khi chạy lặp.
2. **Lệch cấu hình test:** `scripts/test_pipeline.ps1` đọc `.env`, trong khi hướng dẫn triển khai và Compose dùng `.env.credentials`. Cần làm test chạy được theo một cấu hình thống nhất.
3. **Smoke test cần kiểm tra lifecycle:** script tạo bảng/prefix/checkpoint riêng nhưng chỉ xóa Kafka topic khi chạy thành công; cần bảo đảm dọn tài nguyên test khi lỗi và không để lại dữ liệu gây nhiễu.
4. **HOT chưa có bằng chứng SLA:** code dùng cửa sổ 1 phút, watermark 2 phút và trigger 10 giây; p95 publish-to-query chưa được đo. Khi replay dữ liệu lịch sử tăng tốc, event time cũ có thể bị watermark loại; phân biệt trường hợp đó với live-like test và backfill.
5. **COLD chưa incremental:** batch đọc toàn bộ raw prefix; processed Parquet đang ghi `overwrite`. Chưa triển khai incremental manifest/checkpoint. Full rebuild là baseline an toàn để kiểm chứng trước.
6. **Cẩn trọng khi thêm incremental:** Doris Unique Key merge-on-write làm lần nạp lại cùng aggregate key có thể thay giá trị; incremental theo từng lô không tự cộng dồn đúng `event_count`/traffic nếu không thiết kế merge hoặc staging/rebuild tương ứng.
7. **Monitoring mới ở mức nền tảng:** Prometheus đã scrape một số target dịch vụ, nhưng Grafana dashboard hiện có một panel traffic; chưa có bộ dashboard vận hành/cảnh báo pipeline được kiểm chứng.
8. **Dashboard nghiệp vụ chưa hoàn tất:** datasource Superset đã đăng ký, nhưng hướng dẫn hiện yêu cầu nhóm tự tạo dashboard HOT/COLD.
9. **Giới hạn môi trường:** đây là stack Compose một broker/worker, Doris một replica và Superset metadata SQLite; phù hợp demo local, không phải HA/production SLA.

### Kiểm tra đã chạy

- `python -m unittest discover -s ingestion\tests -v`: **2 test pass**.
- `docker compose config --quiet`: **hợp lệ**.
- Smoke test end-to-end chưa được chạy trong lượt rà soát này.

## Phân công theo ownership

Điền tên thành viên vào bốn vai trò dưới đây. Hai owner HOT/COLD chịu trách nhiệm kiểm thử logic của nhánh mình; owner benchmark phụ trách tích hợp và đo end-to-end; owner platform nhận các việc cấu hình/hỗ trợ nhẹ, không sở hữu thêm một nhánh xử lý dữ liệu.

### Thành viên 1 — HOT path

**Phạm vi chính:** `pipelines/hot/`, `pipelines/postgres_sink.py`, `infrastructure/postgres/`, truy vấn/dashboard HOT trong Superset.

- Kiểm chứng window, watermark, dedup, checkpoint, upsert và backfill; thêm test cho event trùng/trễ, restart và retry.
- Định nghĩa phép đo publish-to-query không dựa nhầm vào event time lịch sử; báo cáo p50/p95, cấu hình và tải.
- Đo mục tiêu HOT p95 ≤ 5 phút bằng live-like test; nếu chưa đạt, ghi số đo, nguyên nhân và bước tiếp theo thay vì nới ngưỡng.
- Đối soát HOT aggregate với fixture; giải thích trường hợp watermark loại sự kiện lịch sử.
- Tạo và kiểm tra ít nhất một dashboard Superset HOT; bàn giao query và định nghĩa freshness cho TV4.

**Bàn giao:** HOT đúng và chạy lặp; có test, số đo latency tái hiện được và dashboard truy vấn PostgreSQL.

### Thành viên 2 — COLD path

**Phạm vi chính:** `pipelines/cold/`, `pipelines/doris_sink.py`, RustFS, `infrastructure/doris/`, truy vấn/dashboard COLD trong Superset.

- Kiểm thử raw Parquet có payload/Kafka lineage; đối chiếu số record và unique event sau dedup.
- Kiểm chứng full-prefix batch hiện tại, schema merge, chạy lại, processed output và ba bảng Doris.
- Kiểm tra dimensions, khoảng thời gian và phép tính `event_count`/bytes/RTT; xác nhận COLD không ghi PostgreSQL.
- Tạo và kiểm tra ít nhất một dashboard Superset lịch sử từ Doris.
- Chỉ làm POC incremental sau khi full rebuild/reconciliation đúng và chứng minh cập nhật aggregate nhiều lô không làm mất hoặc đếm đôi dữ liệu. Giữ full rebuild làm đường phục hồi.
- Bàn giao thời gian batch, kích thước raw/processed, tài nguyên và việc đo là full scan hay incremental.

**Bàn giao:** raw và Doris đối soát được; batch lặp lại cho kết quả logic ổn định; dashboard truy vấn Doris. Incremental chưa an toàn thì dừng ở thiết kế/POC.

### Thành viên 3 — Benchmark và tích hợp end-to-end

**Phạm vi chính:** `benchmark/`, `scripts/test_pipeline.ps1`, fixture/kịch bản integration test và báo cáo kết quả.

- Sửa smoke test để dùng đúng cấu hình credential của dự án; tách biệt topic/table/prefix/checkpoint và dọn tài nguyên test kể cả khi lỗi.
- Mở rộng integration/reconciliation test trên fixture dùng chung. TV1/TV2 vẫn sở hữu unit test và test logic bên trong HOT/COLD.
- Chuẩn hóa cách ghi nhận số record và thời gian publish của producer để benchmark; phối hợp TV1/TV2 về event contract, chỉ sửa producer trong phạm vi cần thiết để đo/đối soát.
- Chạy benchmark toàn hệ thống ít nhất ba lượt với cùng dataset/cấu hình; không chạy producer replay và batch benchmark chồng nhau.
- Thu thập producer throughput, HOT p50/p95, COLD raw/batch duration, số liệu đối soát, CPU/RAM và sai khác giữa các lượt. Yêu cầu HOT/COLD owner cung cấp số liệu module.
- Điều tra lỗi tích hợp và chuyển lỗi theo đúng owner; xác nhận lại test/benchmark sau khi sửa.
- Tổng hợp baseline và checklist demo; không tự đặt ngưỡng throughput trước khi có số liệu.

**Bàn giao:** smoke/integration test chạy lặp và cleanup an toàn; benchmark có ít nhất ba lượt so sánh được; báo cáo chỉ rõ cấu hình, kết quả, sai khác và lỗi còn tồn tại.

### Thành viên 4 — Platform

**Phạm vi chính:** cấu hình Compose hiện có, `infrastructure/prometheus/`, provisioning/dashboard Grafana hiện có và tài liệu triển khai/vận hành.

**Giới hạn tải:** ưu tiên việc nhỏ, độc lập, ít rủi ro; không nhận viết lại kiến trúc, triển khai cloud/HA, xây alerting phức tạp hoặc làm thêm một pipeline. Nếu phát sinh hạng mục platform lớn, báo nhóm để giảm scope hoặc phân lại.

- Sửa lệch `.env`/`.env.credentials` trong smoke test cùng TV3 và kiểm tra `docker compose config --quiet`.
- Rà soát health/status của Compose và các Prometheus scrape target hiện có; ghi lại target nào chưa lên/không scrape được, chuyển lỗi ứng dụng cho owner HOT/COLD.
- Bổ sung hoặc chỉnh nhẹ dashboard Grafana từ metrics có sẵn: trạng thái target, Kafka lag, CPU/RAM. Không tự tạo metric nghiệp vụ mới; phối hợp TV1/TV2 khi cần freshness.
- Chỉ thêm alert đơn giản khi rule và nơi nhận thông báo đã được nhóm thống nhất; nếu chưa có kênh notification thì ghi rõ giới hạn, không giả định alert đã vận hành.
- Cập nhật runbook ngắn: lệnh khởi động, kiểm tra trạng thái/log, link dashboard, cách chạy smoke test và dừng Compose an toàn.
- Hỗ trợ buổi demo và ghi lại lỗi môi trường/cấu hình để owner tương ứng xử lý.

**Bàn giao:** cấu hình Compose hợp lệ; hướng dẫn chạy dễ theo; dashboard Grafana cơ bản hiển thị tình trạng dịch vụ; danh sách lỗi môi trường được chuyển đúng owner. Sau khi hoàn tất, hỗ trợ test/demo thay vì tự mở rộng scope.

## Lịch 3–4 tuần

| Thời gian | Công việc và mốc kiểm chứng |
|---|---|
| **Tuần 1 — Chốt hợp đồng và đường test** | TV1/TV2 duyệt event contract HOT/COLD; TV3 chuẩn bị fixture, số liệu producer và sửa cấu hình/cleanup smoke test, ghi baseline ban đầu; TV4 xử lý cấu hình Compose/credential và kiểm tra scrape target. Cả nhóm thống nhất cách đo HOT latency và đối soát. |
| **Tuần 2 — Hoàn thiện hai nhánh, kiểm tra platform** | TV1/TV2 kiểm thử HOT và COLD song song, gồm restart/backfill/full rebuild; TV3 chạy integration test trên fixture; TV4 hoàn thành các chỉnh sửa platform nhỏ và hướng dẫn chạy. Demo fixture cuối tuần. |
| **Tuần 3 — Benchmark và sửa lỗi tích hợp** | TV3 điều phối tối thiểu ba lượt benchmark, các owner cung cấp số liệu module và sửa lỗi theo phân công; TV4 hỗ trợ môi trường/dashboard. Cả nhóm xác nhận Superset HOT/COLD, monitoring và reconciliation. |
| **Tuần 4 — Ổn định và bàn giao (nếu có)** | Ưu tiên sửa lỗi, chạy lại test/benchmark sau sửa, hoàn tất runbook và demo end-to-end. TV4 giữ scope nhẹ, hỗ trợ demo; không mở rộng HA/cloud nếu tiêu chí nghiệm thu chưa đạt. |

Nếu chỉ có 3 tuần, bỏ incremental batch production-scope và giữ nó ở POC/thiết kế; không bỏ test dữ liệu, đối soát, monitoring cơ bản hay benchmark baseline. TV4 chỉ nhận các việc platform nhỏ đã liệt kê; ưu tiên giảm scope phụ trước khi giao thêm việc cho vai trò này.

## Thứ tự ưu tiên

### Bắt buộc cho demo end-to-end

1. Sửa smoke test để chạy được bằng cấu hình credential hiện tại và cleanup an toàn.
2. Chốt hợp đồng event ID/schema, báo cáo số event nguồn và kiểm thử replay.
3. Kiểm chứng HOT restart/upsert/backfill và đo publish-to-query p95.
4. Kiểm chứng COLD full rebuild, chạy lại, dedup và reconciliation với Doris.
5. Có dashboard truy vấn HOT/COLD, Grafana cho tình trạng dịch vụ, cùng baseline benchmark lặp.

### Chỉ làm khi các mục bắt buộc ổn định

- COLD incremental batch; chỉ chấp nhận khi chứng minh cập nhật tổng hợp qua nhiều lô không làm mất hoặc đếm đôi dữ liệu.
- Alert notification nâng cao, scale/HA, cloud deployment, Airflow/Trino/Iceberg hoặc thay đổi kiến trúc lớn.

## Phụ thuộc và quy tắc phối hợp

1. TV1 và TV2 thống nhất hợp đồng sự kiện giữa producer/Kafka và hai consumer; không thay schema/key âm thầm.
2. HOT/COLD owner làm song song sau khi chốt fixture; thống nhất dimensions và ý nghĩa count trước khi đối soát.
3. TV3 chuẩn bị integration/benchmark harness; HOT/COLD owner cung cấp query, expected counts, metrics và test hooks cho phần mình.
4. TV4 chỉ xử lý cấu hình, scrape/dashboard và tài liệu nhỏ; lỗi logic được chuyển cho HOT/COLD owner, lỗi benchmark/integration cho TV3.
5. Full replay và batch benchmark tiêu thụ tài nguyên đáng kể: không chạy đồng thời; ghi trạng thái checkpoint, topic, volume và dữ liệu đầu vào.
6. Test/benchmark dùng topic, table, prefix và checkpoint riêng. Không dùng `docker compose down -v` để reset stack dữ liệu chung.
7. Mỗi tuần demo ngắn; từng owner cập nhật trạng thái, PR, kết quả test và blocker. Thay đổi cần thiết về scope được nhóm thống nhất trước khi làm.

## Tiêu chí nghiệm thu chung

- Một lần replay có số dòng đọc/hợp lệ/bị loại/publish và số lượng có thể đối soát.
- Event trùng/retry không làm sai tổng logical records; HOT checkpoint/restart và COLD batch chạy lại đã được kiểm thử.
- HOT p95 publish-to-query được đo trong live-like test; mục tiêu ≤5 phút được xác nhận hoặc báo rõ chưa đạt.
- Raw Parquet còn payload/lineage; COLD hourly/daily/service aggregate khớp fixture và có quy tắc rõ khi batch được chạy lại.
- Superset truy vấn được cả PostgreSQL HOT và Doris COLD; Grafana cho biết target/job hoặc consumer nào có vấn đề.
- Smoke/integration test không phụ thuộc dữ liệu cũ, dọn tài nguyên test khi thành công/lỗi và không xóa volume dùng chung.
- Benchmark có ít nhất ba lượt cùng cấu hình, số liệu count/latency/duration/resource và ghi chú khác biệt giữa các lượt.
- Có hướng dẫn chạy, kiểm tra trạng thái, backfill/batch, xem logs/metrics và dừng an toàn.

Đây là mục tiêu nền tảng demo end-to-end cho nhóm; không mặc định cam kết production SLA, HA đa node, bảo mật production hay autoscaling.
