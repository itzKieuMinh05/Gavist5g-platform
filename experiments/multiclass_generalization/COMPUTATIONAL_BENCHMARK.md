# Hiệu năng cục bộ

AMD Ryzen 7 5700U, 15.3 GiB RAM khả dụng cho hệ điều hành theo psutil, Python 3.12.10. Mô hình bảng một luồng, PyTorch CPU hai luồng. Thời lượng quan sát 30 s độc lập với chi phí xử lý. ARTT còn cần đợi kết thúc phiên.

## Tạo đặc trưng từ dữ liệu theo giây trong RAM

|   width |   seconds_rows |    windows |   p50_ms |   p95_ms |   amortized_ms |
|--------:|---------------:|-----------:|---------:|---------:|---------------:|
| 10.0000 |    317279.0000 | 35877.0000 | 839.0118 | 851.8564 |         0.0234 |
| 30.0000 |    317279.0000 | 13104.0000 | 649.2411 | 693.9264 |         0.0495 |
| 60.0000 |    317279.0000 |  6317.0000 | 581.1645 | 587.2762 |         0.0920 |

Bộ trích đặc trưng chạy trên toàn bộ dữ liệu sau khi nạp, 5 lượt đo sau warmup. Amortized là thời gian chia cho số cửa sổ hợp lệ, không phải độ trễ xử lý một cửa sổ riêng.

## Offline 19 biến, một cửa sổ

| model    |   fit_s |   load_p50_ms |   load_p95_ms |   batch_p50_ms |   batch_p95_ms |   throughput |   artifact_bytes |
|:---------|--------:|--------------:|--------------:|---------------:|---------------:|-------------:|-----------------:|
| RF       |  3.0653 |        6.3508 |        7.5949 |         6.5659 |         8.7884 |     152.3020 |          2233824 |
| LGBM     |  0.4216 |        8.1507 |        9.6674 |         0.5400 |         1.2748 |    1851.8519 |           478754 |
| HDBSCAN  |  0.1302 |        0.9181 |        1.2572 |         0.2408 |         0.5165 |    4153.6864 |           815425 |
| H+RF     |  3.1955 |        6.8431 |        8.3848 |         6.9647 |         9.2553 |     143.5812 |          3049082 |
| H+LGBM   |  0.5518 |        8.6290 |        9.3737 |         1.0648 |         1.5008 |     939.1435 |          1294023 |
| XGB      |  1.0450 |       11.9244 |       12.8801 |         0.2496 |         0.3737 |    4006.4103 |           834479 |
| CatBoost |  4.4845 |        0.7541 |        1.0557 |         0.4995 |         0.8164 |    2002.2024 |           222466 |
| HistGB   |  1.1625 |        4.6984 |        5.5964 |         4.3308 |         6.2874 |     230.9042 |           777874 |

[80 phép đo bảng](computational_benchmark.csv) · [15 phép đo mạng](deep_benchmark.csv). Batch 1, 128, 512, 1024, 2000. Bỏ một lượt làm nóng, đo 100 lần cho batch 1, 20 lần cho batch lớn và 10 lần đọc artifact từ ổ đĩa có thể đã cache. Mỗi lần chọn một đoạn liên tục với seed 42. Throughput = 1000 × batch / p50 ms. Inference gồm bù giá trị, biến đổi cần thiết, định tuyến và chọn lớp. Mạng dùng microbatch tối đa 256. Thời gian fit cuối không gồm tuning, Hybrid cộng thời gian fit hai thành phần. Artifact ở định dạng pickle hoặc pt, chưa nén.

Đỉnh working set tích lũy của tiến trình benchmark bảng 455.3 MiB, mạng 587.0 MiB. Đây là đỉnh toàn tiến trình đo gồm dữ liệu và thư viện, không phải RAM riêng của mỗi mô hình hoặc đỉnh khi tìm tham số. p95 với ít lượt đo chỉ mang tính tham khảo.

Đọc/ghi Doris và end-to-end qua hệ thống chưa đo. Benchmark COLD cũ dùng pipeline và artifact khác. Không cộng thời gian cũ vào số mới.

![training_time](figures/training_time.png)
![inference](figures/inference.png)
![latency_accuracy](figures/latency_accuracy.png)
