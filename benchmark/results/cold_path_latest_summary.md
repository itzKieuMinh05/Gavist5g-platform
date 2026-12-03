# Kết quả Benchmark Luồng COLD (Apache Doris · Hybrid AI · Superset)

- **Thời điểm đo:** `2026-12-03T08:10:08`
- **Môi trường:** Windows-10-10.0.26300-SP0 · Host CPU: `8` · Docker: `8` CPUs / `3.83` GiB RAM
- **Quy mô dữ liệu trong Doris:** `228,101` sự kiện (`46.458 GB`), từ `2024-05-10 10:57:45` đến `2024-09-18 20:40:48`
- **Đối soát 4 bảng Doris (`fact` = `service_summary` = `traffic_daily` = `traffic_hourly`):** `PASS 100%`

## 1. Tốc độ truy vấn OLAP trên Apache Doris (Bảng gốc vs Bảng tổng hợp)

| Bài toán truy vấn | Quét `traffic_event_fact` p50 (ms) | Bảng tổng hợp p50 (ms) | Tăng tốc (Speedup) |
| --- | ---: | ---: | ---: |
| `service_summary` | 126.50 | 86.68 | **1.46x** |
| `traffic_daily` | 104.41 | 102.20 | **1.02x** |
| `traffic_hourly` | 99.40 | 78.25 | **1.27x** |

## 2. Tốc độ & Độ chính xác Mô hình AI (`random_forest` vs `hybrid_hdbscan_rf`)

- Tổng cửa sổ 30s: `5,081` (`train=3,967`, `test=1,114`, chia theo phiên độc lập).
- Cân bằng lớp: Gaming `3,604` (70.93%) · Streaming `1,477` (29.07%).
- Thời gian trích xuất cửa sổ 30s từ Doris: p50 = `9273.06 ms`.

| Mô hình | Accuracy | Macro F1 | F1 (Gaming) | F1 (Streaming) | Fit p50 (ms) | Predict 5.081 win p50 (ms) | Throughput (win/s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `random_forest` | 0.9991 | 0.9991 | 0.9992 | 0.9990 | 388.05 | 20.67 | 245,815.2 |
| `hybrid_hdbscan_rf` | 0.9991 | 0.9991 | 0.9992 | 0.9990 | 862.91 | 667.74 | 7,609.2 |

### Phân bổ định tuyến Hybrid HDBSCAN + RF (toàn bộ 5.081 cửa sổ)

| Nhánh định tuyến (`route`) | Số cửa sổ | Tỷ lệ (%) |
| --- | ---: | ---: |
| `majority_label` | 2,462 | 48.46% |
| `random_forest` | 1,505 | 29.62% |
| `rf_from_outlier` | 1,107 | 21.79% |
| `unknown_outlier` | 7 | 0.14% |

## 3. Độ trễ phản hồi 9 biểu đồ Dashboard Superset (API `/api/v1/chart/data`)

- Tất cả 9 biểu đồ thành công: `PASS (9/9)`
- Tổng độ trễ tuần tự (không cache / có cache): `2864.4 ms` / `2821.2 ms`
- Biểu đồ chậm nhất (critical path, không cache / có cache): `586.2 ms` / `758.8 ms`

| Biểu đồ | Số dòng | Không cache p50 (ms) | Có cache p50 (ms) |
| --- | ---: | ---: | ---: |
| 1. Tổng lưu lượng theo dịch vụ (Bytes) | 6 | 310.97 | 246.93 |
| 2. Độ trễ trung bình & độ trễ đỉnh theo dịch vụ (RTT ms) | 6 | 250.34 | 235.04 |
| 3. Xu hướng lưu lượng theo ngày (traffic_daily) | 32 | 278.38 | 214.41 |
| 4. Biến động lưu lượng theo giờ (traffic_hourly) | 105 | 242.60 | 258.39 |
| 5. So sánh hiệu năng mô hình AI (Hybrid HDBSCAN+RF vs Random Forest) | 2 | 269.13 | 292.94 |
| 6. Phân bố cụm HDBSCAN & phát hiện ngoại lai (-1) | 6 | 316.41 | 234.31 |
| 7a. Ma trận nhầm lẫn theo mô hình (Confusion Matrix) | 8 | 311.20 | 308.32 |
| 7b. Đặc trưng băng thông & Burst Ratio từng cụm HDBSCAN | 6 | 299.22 | 272.10 |
| 7c. Chi tiết dự đoán phân loại trên cửa sổ 30 giây | 1,000 | 586.16 | 758.75 |

## 4. Mức tiêu thụ tài nguyên Docker (khi chạy COLD Serving: Doris + Superset)

| Container | CPU % | RAM Usage / Limit | RAM % |
| --- | ---: | --- | ---: |
| `gavist5g-superset` | 0.03% | 247.2MiB / 768MiB | 32.19% |
| `gavist5g-postgres` | 0.00% | 34.44MiB / 512MiB | 6.73% |
| `gavist5g-doris-be` | 36.90% | 1.014GiB / 3GiB | 33.80% |
| `gavist5g-doris-fe` | 89.18% | 1.285GiB / 2GiB | 64.27% |
