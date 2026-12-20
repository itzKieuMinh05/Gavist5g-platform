# Phase 05 · Vì sao điểm nhị phân cao

Câu hỏi có hai phần. Tín hiệu có đủ mạnh để tách hai nhóm khi cách ly phiên hay không, và nếu bỏ riêng các phiên cùng nhóm khỏi train thì điểm thay đổi thế nào. Mọi phép đo ở đây dùng development. Không thể suy ra nguyên nhân của đúng một lỗi trong benchmark cũ vì thiếu danh sách phiên và dữ liệu lúc đó.

## Chỉ dùng một ngưỡng

Huấn luyện cây độ sâu 1, tối thiểu 15 mẫu mỗi lá, riêng từng biến trong từng fold. Bảng là accuracy ngoài fold gộp, bốn fold chung nhóm đã khóa. Chỉ dùng biến tại cửa sổ đang xét.

|   width_s |   active_fraction |   mean_mbps |   p95_mbps |   rtt_median_ms |
|----------:|------------------:|------------:|-----------:|----------------:|
|  5.000000 |          0.919966 |    0.854084 |   0.863412 |        0.851239 |
| 10.000000 |          0.960694 |    0.923044 |   0.930366 |        0.847360 |
| 15.000000 |          0.975868 |    0.953302 |   0.959259 |        0.843851 |
| 30.000000 |          0.978229 |    0.995752 |   0.998726 |        0.840166 |
| 60.000000 |          0.963094 |    0.998453 |   0.999116 |        0.836685 |

Ở 30 giây, ngưỡng mean_mbps học trên bốn tập train nằm trong khoảng 0.5540–0.6626 Mbps. Phía thấp hơn hoặc bằng ngưỡng được dự đoán là Gaming, phía trên là Streaming. Mỗi ngưỡng chỉ được chấm trên fold ngoài tương ứng. Active_fraction còn phản ánh việc thiếu giây ghi nhận. Không thể diễn giải biến này như bằng chứng người dùng thật sự nhàn rỗi.

| application   |   windows |      p01 |   median |      p99 |   errors |   recall |
|:--------------|----------:|---------:|---------:|---------:|---------:|---------:|
| Crave         |       807 |  9.18557 | 20.14656 | 27.55318 |        0 |  1.00000 |
| LOL           |      1558 |  0.03103 |  0.13217 |  0.18987 |        0 |  1.00000 |
| Netflix       |       150 | 18.06324 | 42.66762 | 65.83647 |        0 |  1.00000 |
| PrimeVideo    |       948 |  0.55826 |  2.16336 | 16.61636 |       18 |  0.98101 |
| TFT           |      1468 |  0.02103 |  0.07623 |  0.29536 |        0 |  1.00000 |
| VAL           |       765 |  0.02061 |  0.36989 |  0.60212 |       12 |  0.98431 |
| YouTube       |      3720 |  1.67211 | 13.15647 | 60.13414 |       10 |  0.99731 |

Đơn vị ba phân vị là Mbps trung bình trên giây quan sát ở từng cửa sổ. Errors và recall ở đây xét đúng nhóm nhị phân cho từng ứng dụng. Khoảng cách lớn giữa lưu lượng game và video giải thích vì sao độ chính xác cao có thể cùng tồn tại với rủi ro leakage. [Ngưỡng từng fold](../results/single_signal_thresholds.csv) · [Bootstrap theo nhóm](../results/single_signal_controls.csv).

## Giữ nguyên cửa sổ validation, gỡ file liên quan khỏi train

Cố tình chia bốn fold phân tầng theo ứng dụng ở mức file với seed 42. Sau đó giữ nguyên validation, bỏ mọi file train chung nhóm thu với validation, huấn luyện lại. A dùng RF gốc 30 cây sâu 5. ABCD dùng RF cố định của Phase 05. Kết quả dưới đây là sau trừ trước. Khoảng phân vị 95% lấy mẫu ghép cặp theo nhóm.

|   fold |   related_groups |   validation |   affected |   original_train |   purged_train |   removed_sessions |
|-------:|-----------------:|-------------:|-----------:|-----------------:|---------------:|-------------------:|
| 0.0000 |           6.0000 |    2036.0000 |   722.0000 |        7380.0000 |      6374.0000 |             9.0000 |
| 1.0000 |           1.0000 |    2404.0000 |    59.0000 |        7012.0000 |      6988.0000 |             1.0000 |
| 2.0000 |           3.0000 |    2170.0000 |   399.0000 |        7246.0000 |      6434.0000 |             6.0000 |
| 3.0000 |           5.0000 |    2806.0000 |   548.0000 |        6610.0000 |      5513.0000 |             8.0000 |

| task       | bundle   |   improved |   lost |   delta_accuracy |   acc_delta_low |   acc_delta_high |   delta_macro_f1 |   macro_delta_low |   macro_delta_high |
|:-----------|:---------|-----------:|-------:|-----------------:|----------------:|-----------------:|-----------------:|------------------:|-------------------:|
| binary     | A        |          0 |      3 |        -0.000319 |       -0.001032 |         0.000000 |        -0.000331 |         -0.001094 |           0.000000 |
| multiclass | A        |         56 |    149 |        -0.009877 |       -0.020910 |        -0.001767 |        -0.010558 |         -0.021642 |          -0.002631 |
| binary     | ABCD     |          0 |      0 |         0.000000 |        0.000000 |         0.000000 |         0.000000 |          0.000000 |           0.000000 |
| multiclass | ABCD     |        132 |    110 |         0.002336 |       -0.011570 |         0.020539 |         0.000444 |         -0.014480 |           0.027246 |

Có 1,728 trong 9,416 cửa sổ validation có file cùng nhóm ở train trước khi loại. Nếu chênh lệch nhỏ, điều đó không hợp thức hóa cách chia bị giao nhóm. Phép thử cũng giảm lượng train và thay đổi trọng số từng nhóm. Đây là kiểm tra độ nhạy trong tập đã bỏ file YouTube chồng lấn, không phải tái dựng các cặp Crave–YouTube cũ. [Các tập con chịu ảnh hưởng](../results/paired_group_purge.csv) · [Chênh lệch ghép cặp](../results/paired_group_purge_delta.csv).


## Tái lập Phase 05 · cơ chế



Seed gốc 42. Chạy tuần tự, giới hạn 1 luồng tính toán trên AMD Ryzen 7 5700U with Radeon Graphics (15.34 GiB RAM), Python 3.12.10. Phiên bản đầy đủ trong [reproducibility.json](../results/reproducibility.json) và [tệp khóa](../configs/requirements.lock). Lệnh từ thư mục gốc, dùng môi trường riêng.

~~~powershell
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_explain.py
~~~
