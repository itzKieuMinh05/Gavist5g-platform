# Superset dashboards

Superset registers two sources at startup:

- `GAVIST 5G HOT PostgreSQL` for `hot.traffic_minute_agg`.
- `GAVIST 5G COLD Apache Doris` for `traffic_hourly`, `traffic_daily`, and `service_summary`.

Build realtime dashboards from the HOT minute aggregates and historical OLAP dashboards from Doris. Superset metadata uses SQLite in the persistent home volume for local single-instance use; it is not the analytics warehouse.

## Dashboard COLD & Hybrid AI (tự động cài sẵn khi khởi động Superset)

File [`gavist5g_cold_ai_dashboard.zip`](./gavist5g_cold_ai_dashboard.zip) chứa trọn bộ Dashboard **GAVIST 5G · Lưu lượng mạng COLD & Kết quả AI** (9 biểu đồ + 7 dataset Apache Doris phủ đủ cả 3 bảng tổng hợp COLD `service_summary`, `traffic_daily`, `traffic_hourly` và 4 bảng AI, cấu hình sẵn cột tính `day_label`, `event_hour`, `cluster_label`, đã ẩn mật khẩu kết nối bằng `XXXXXXXXXX`).

Khi chạy `docker compose up -d`, service `superset-init` ([configure_databases.py](../../infrastructure/superset/config/configure_databases.py)) sẽ **tự động import** file zip này vào Superset nếu Dashboard chưa tồn tại và tự gắn đúng kết nối **GAVIST 5G COLD Apache Doris** theo `.env.credentials` của máy — các thành viên **không cần bấm Import tay hay nhập lại mật khẩu Doris**.

### Bước chuẩn bị dữ liệu trên Doris

- **Trên máy đã nạp sẵn Doris (8 GB RAM):** chỉ cần bật `doris-fe`, `doris-be`, `superset` (không cần bật Kafka/Spark):
  ```powershell
  docker compose up -d --wait doris-fe doris-be superset
  ```
- **Trên máy chạy lại toàn bộ pipeline từ đầu (16 GB RAM):** chạy xong luồng COLD (`cold-batch`) để có dữ liệu trong `traffic_event_fact`, `service_summary`, `traffic_hourly`, `traffic_daily`, sau đó chạy mô hình AI Hybrid HDBSCAN + Random Forest để ghi `run_id = 'latest'` vào Doris:
  ```powershell
  pip install pymysql pandas numpy scikit-learn hdbscan
  python .\scripts\run_cold_ml.py
  docker compose up -d --wait superset
  ```
- Mở Superset tại `http://localhost:8085`, đăng nhập theo `.env.credentials`, chọn dashboard **GAVIST 5G · Lưu lượng mạng COLD & Kết quả AI** — toàn bộ 9 biểu đồ sẽ tự động hiển thị dữ liệu mới nhất (`run_id = 'latest'`).

### Import thủ công (dự phòng khi cần khôi phục hoặc ghi đè Dashboard)

Nếu đã từng chỉnh/xóa Dashboard và muốn nạp lại bản chuẩn:
1. Vào **Dashboards** → bấm nút **Import** (góc phải trên) → chọn `dashboards/superset/gavist5g_cold_ai_dashboard.zip`.
2. Nếu Superset hỏi mật khẩu cho **GAVIST 5G COLD Apache Doris**, nhập đúng `DORIS_PASSWORD` trong `.env.credentials`.

### Danh sách 9 biểu đồ trong Dashboard

| Phần | Biểu đồ | Bảng Doris | Thiết lập chính |
| --- | --- | --- | --- |
| **COLD & QoS** | `1. Tổng lưu lượng theo dịch vụ (Bytes)` | `service_summary` | Horizontal Bar: `service_type` vs `SUM(traffic_bytes)`, chia màu `service_category` |
| **COLD & QoS** | `2. Độ trễ trung bình & độ trễ đỉnh theo dịch vụ (RTT ms)` | `service_summary` | Horizontal Grouped Bar: `service_type` vs Weighted `AVG RTT (ms)` & `MAX(peak_rtt_ms)` |
| **COLD & QoS** | `3. Xu hướng lưu lượng theo ngày (traffic_daily)` | `traffic_daily` | Stacked Bar: cột tính `day_label` (`YYYY-MM-DD`) vs `SUM(traffic_bytes)`, chia màu `service_category` |
| **COLD & QoS** | `4. Biến động lưu lượng theo giờ (traffic_hourly)` | `traffic_hourly` | Line Chart: cột tính `event_hour` vs `SUM(traffic_bytes)`, chia màu `service_category` |
| **Hybrid AI** | `5. So sánh hiệu năng mô hình AI` | `ai_model_metrics` | Horizontal Grouped Bar (`run_id = 'latest'`): `model` vs `Accuracy`, `Macro F1`, `Fit Time (s)` |
| **Hybrid AI** | `6. Phân bố cụm HDBSCAN & phát hiện ngoại lai (-1)` | `ai_cluster_summary` | Horizontal Stacked Bar (`run_id = 'latest'`): `cluster_label` × `label_name` vs `SUM(window_count)` |
| **Hybrid AI** | `7a. Ma trận nhầm lẫn theo mô hình` | `ai_confusion_matrix` | Table (`run_id = 'latest'`): `model`, `actual_label`, `predicted_label`, `window_count` |
| **Hybrid AI** | `7b. Đặc trưng băng thông & Burst Ratio từng cụm HDBSCAN` | `ai_cluster_summary` | Table (`run_id = 'latest'`): `cluster_label`, `label_name`, `window_count`, `avg_window_mbps`, `avg_burst_ratio` |
| **Hybrid AI** | `7c. Chi tiết dự đoán phân loại trên cửa sổ 30 giây` | `ai_predictions` | Table (`run_id = 'latest'`, có tìm kiếm & phân trang): `model`, `session_id`, `window_start`, `actual_label`, `predicted_label`, `mean_mbps`, `max_mbps`, `burst_ratio` |

---

## Nhập kết quả AI từ Colab vào Doris (luồng cũ / dự phòng)

Giữ nguyên file `gavist_ml_results.zip` do notebook xuất. Chạy từ thư mục gốc project trong PowerShell với Python 3.11 trở lên.

```powershell
docker compose up -d --wait doris-fe doris-be
python .\scripts\import_ai_results.py "$env:USERPROFILE\Downloads\gavist_ml_results.zip"
docker compose up -d --wait superset
```

Đổi đường dẫn ZIP nếu file nằm ở thư mục khác. Script tạo các bảng bằng tài khoản quản trị cục bộ, nhập kết quả bằng tài khoản ứng dụng từ Compose và đối soát số dòng với ZIP. Với database hoặc user Doris khác mặc định, truyền `--database` và `--user` tương ứng. Ghi lại `run_id` được in ra. Nạp lại cùng file ZIP sẽ cập nhật theo khóa của lần chạy đó. ZIP mới có `run_id` riêng để giữ lịch sử.

## Tạo dashboard xem chung lưu lượng và AI

1. Mở Superset tại `http://localhost:8085`. Vào **Data → Datasets → + Dataset**. Chọn database **GAVIST 5G COLD Apache Doris** và schema `gavist5g_warehouse`.
2. Đăng ký các bảng trong danh sách bên dưới. ZIP chỉ có K-Means sẽ cung cấp `ai_clusters` và `ai_cluster_summary`. Thêm các bảng phân loại sau khi có kết quả Decision Tree và Random Forest.
3. Vào **Charts → + Chart**. Tạo từng biểu đồ, chọn **No filter** ở khoảng thời gian để xem dữ liệu lịch sử, rồi lưu tất cả vào cùng dashboard. Với mỗi biểu đồ AI, lọc `run_id IN (<mã lần chạy>)` để các biểu đồ cùng hiển thị một lần chạy. Khi nhập ZIP mới, cập nhật bộ lọc đó.

| Biểu đồ | Dataset | Thiết lập |
| --- | --- | --- |
| Lưu lượng Gaming và Streaming | `traffic_event_fact` | Pie hoặc bar, nhóm theo `service_category`, metric `SUM(traffic_bytes) / 1000000.0` tính theo MB |
| Macro F1 và Accuracy | `ai_model_metrics` | Table ở chế độ **Raw records**, chọn `model`, `macro_f1`, `accuracy`, `test_windows`, `fit_seconds` |
| Cụm K-Means | `ai_cluster_summary` | Table, chọn `cluster`, `label_name`, `window_count`, `avg_window_mbps` |
| Ma trận nhầm lẫn | `ai_confusion_matrix` | Table, chọn `model`, `actual_label`, `predicted_label`, `window_count` |
| Dự đoán từng cửa sổ 30 giây | `ai_predictions` | Table, chọn `model`, `session_id`, `window_start`, `actual_label`, `predicted_label` |

Trong dashboard, dùng **Edit dashboard** để xếp biểu đồ lưu lượng cạnh điểm mô hình. Đặt kết quả K-Means và ma trận nhầm lẫn ở hàng kế tiếp, rồi để bảng dự đoán chi tiết ở cuối. Macro F1 và Accuracy phản ánh tập kiểm thử của lần chạy được chọn. Xem kèm số cửa sổ và số phiên kiểm thử khi báo cáo kết quả.
