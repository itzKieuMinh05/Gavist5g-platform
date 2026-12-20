# Phase 03 · Dữ liệu quan sát được và đặc trưng

**PASS**. Thống kê mô tả và hình chỉ sử dụng 86 phiên development, 662,978 sự kiện. Phần test chỉ kiểm tra trùng và coverage mù. Không có Apple TV. VAL là Valorant, LOL là League of Legends, TFT là Teamfight Tactics. Nhãn Crave có thật trong Doris, nhưng có rủi ro về nguồn như đã nêu ở Phase 02.

## Cân bằng và tín hiệu

| application   |   events |   sessions |   median_minutes |   median_observed_fraction |   median_session_mean_mbps |   median_session_rtt_ms |
|:--------------|---------:|-----------:|-----------------:|---------------------------:|---------------------------:|------------------------:|
| Crave         |    49320 |          7 |          101.117 |                      0.301 |                     22.555 |                  24.000 |
| LOL           |   105105 |         13 |           70.100 |                      0.927 |                      0.128 |                 104.500 |
| Netflix       |    39875 |         10 |           73.050 |                      0.143 |                     35.253 |                  34.375 |
| PrimeVideo    |    80735 |         10 |           95.817 |                      0.315 |                      2.670 |                  40.167 |
| TFT           |    97221 |         11 |           75.267 |                      0.981 |                      0.101 |                 104.500 |
| VAL           |    47509 |          9 |           48.533 |                      0.929 |                      0.365 |                  94.500 |
| YouTube       |   243213 |         26 |          143.867 |                      0.325 |                     23.157 |                  31.000 |

![Cân bằng theo đơn vị](../figures/eda/class_balance.png)

Hai chỉ số cuối là trung vị qua các phiên của băng thông trung bình trên giây quan sát và của trung vị RTT từng giây. Ví dụ, trung vị theo phiên là 31 ms với YouTube, thấp hơn nhiều phiên game và vẫn có các phiên YouTube RTT rất cao. RTT trong Doris là độ trễ mạng, không đo thời gian chờ phát hoặc rebuffering. Mẫu có cả truy cập cố định. Chưa có cơ sở quy khác biệt cho riêng 5G.

![Băng thông và RTT](../figures/eda/session_distributions.png)

Không có RTT thiếu hoặc sự kiện có byte bằng 0 trên development. Do đó observed_zero_ratio hằng trên các cửa sổ đã tạo. Giữ để kiểm chứng đặc tả, không dùng để suy ra thời gian nhàn rỗi. Có 1,604 dòng trùng trên hình chiếu các trường đo khi bỏ số thứ tự và Kafka. ID sự kiện khác nhau, schema không giữ IP nên không tự xóa. [Missingness](../results/eda_missingness.csv) · [Theo ứng dụng](../results/eda_applications.csv) · [Theo phiên](../results/eda_sessions.csv).

## Quan hệ giữa các biến

Tương quan Spearman giữa mean_mbps và p95_mbps cấp phiên là 0.936. Giữa mean_mbps và median_second_rtt_ms là -0.575. Đây là quan hệ mô tả, có thể bị chi phối bởi nhóm ứng dụng. Các biến tốc độ tương quan cao cần được kiểm tra bằng loại bỏ nhóm biến. [Ma trận đầy đủ ở cửa sổ 30 s](../results/eda_window_correlations.csv). Ô trống là hệ số không xác định do biến hằng.

![Tương quan theo phiên](../figures/eda/session_correlations.png)

## Mẫu số thay đổi theo cửa sổ

|   window_s |   sessions |   candidates |       kept |    dropped |     seconds |      kept_s |   window_coverage |   signal_coverage |
|-----------:|-----------:|-------------:|-----------:|-----------:|------------:|------------:|------------------:|------------------:|
|     5.0000 |    86.0000 |   98590.0000 | 56601.0000 | 41989.0000 | 229229.0000 | 210365.0000 |            0.5741 |            0.9177 |
|    10.0000 |    86.0000 |   49336.0000 | 25950.0000 | 23386.0000 | 229229.0000 | 193212.0000 |            0.5260 |            0.8429 |
|    15.0000 |    86.0000 |   32926.0000 | 19808.0000 | 13118.0000 | 229229.0000 | 200410.0000 |            0.6016 |            0.8743 |
|    30.0000 |    86.0000 |   16502.0000 |  9416.0000 |  7086.0000 | 229229.0000 | 189413.0000 |            0.5706 |            0.8263 |
|    60.0000 |    86.0000 |    8296.0000 |  4525.0000 |  3771.0000 | 229229.0000 | 183008.0000 |            0.5454 |            0.7984 |

Cả 86 phiên development đều có cửa sổ ở mọi kích thước, nên tập phiên chung bao phủ toàn bộ development. Từng độ dài vẫn chọn các đoạn thời gian khác nhau. Netflix ở 30 s chỉ giữ 150/1.672 khoảng và 1.947/7.189 giây quan sát. Ở 60 s, coverage cửa sổ chỉ còn 2,73%. Dùng điểm trên cửa sổ hợp lệ để đánh giá phân loại và báo thêm coverage. Có 5.557 cửa sổ 5 s không đủ cặp liền kề cho sai phân. Không suy diễn hoạt động từ các giây thiếu.

![Độ phủ](../figures/eda/window_coverage.png)

Kiểm tra mù giữa development và holdout có 84 cặp chuỗi byte giống hệt ở 5 s (24 cửa sổ phía holdout) và một cặp ở 10 s. Không có cặp giống cả RTT, không cùng ngày ghi trong Doris, không có chuỗi trùng hệt liên tiếp kéo dài hơn 10 giây. Ở 5 s, trung vị chỉ hai giây có quan sát trong các cặp giống hệt. Chưa có dấu hiệu đoạn thu dài bị sao chép sau xử lý. Va chạm mẫu ngắn vẫn có thể làm cách đánh giá băng thông đơn thuần lạc quan. Không xóa các mẫu theo test.

[Va chạm ngắn](../results/short_signal_collisions.csv) · [Giữ/bỏ theo lớp](../results/window_coverage.csv) · [Đặc tả](feature_spec.md) · [NaN từng biến](../results/feature_missingness.csv).


## Tái lập Phase 03



Seed gốc 42. Chạy tuần tự, giới hạn 1 luồng tính toán trên AMD Ryzen 7 5700U with Radeon Graphics (15.34 GiB RAM), Python 3.12.10. Phiên bản đầy đủ trong [reproducibility.json](../results/reproducibility.json) và [tệp khóa](../configs/requirements.lock). Lệnh từ thư mục gốc, dùng môi trường riêng.

~~~powershell
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/03_features.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/03_collisions.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/03_eda.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/03_report.py
~~~
