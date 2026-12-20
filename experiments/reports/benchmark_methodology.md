# Phase 06 · Độ chính xác và chi phí tính toán

**PASS** · Đo 51 cấu hình đã khóa. 2,392,920 dự đoán được đối chiếu trong hai phép đo có suy luận, 0 khác biệt so với dự đoán test gốc. Không chọn lại mô hình.

## Hai cấu hình đã chọn

- RF 7 ứng dụng quan sát 60 giây. Từ ma trận giây đã căn tới nhãn, trung vị một mẫu 4.960 ms, p95 7.000 ms. Với lô 128 mẫu đạt 16,025 cửa sổ/giây. Độ lệch chuẩn giữa trung bình sáu khối đo một mẫu là 0.431 ms. Tệp mô hình 0.246 MiB.
- XGBoost nhị phân quan sát 10 giây. Trung vị 1.290 ms, p95 2.034 ms và thông lượng lô 79,125 cửa sổ/giây. Quyết định ở Phase 05 ưu tiên cửa sổ ngắn trong biên điểm đã đặt. Hai dòng này khác tác vụ và mẫu, không dùng để tính tỷ số tăng tốc.

Đối chứng phân cấp XGBoost mất 3.056 ms ở trung vị với cửa sổ 30 giây. Trong 115 lỗi, 1 lỗi do chọn sai nhóm và 114 lỗi do phân loại ứng dụng trong đúng nhánh. [Phân rã lỗi](../results/final_test_hierarchy.csv).

Các số trên chỉ phản ánh khâu tính toán cục bộ sau khi có dữ liệu. Thời gian đầu tiên nhận được nhãn còn phụ thuộc vị trí bắt đầu trong cửa sổ, mật độ quan sát, hàng đợi, thời gian đến muộn và các bước vận chuyển.

## Giao thức

1. Đọc [khóa mô hình](../configs/model_lock.json), kiểm tra lại hash của mô hình và [dự đoán test](../evaluation/test_pass.json). Tải đúng tệp joblib, không dùng kết quả huấn luyện đo tốc độ để thay thế. Chạy tuần tự từng tiến trình con, thứ tự mô hình xáo một lần với seed 42. Python, thư viện và dữ liệu dùng chung. Ghép affinity của từng tiến trình với CPU logic 8. BLAS, OpenMP và bộ học giới hạn một luồng, kiểm tra cấu hình thư viện trong từng tiến trình.
2. Đọc lại giây quan sát từ snapshot Doris và căn theo quy tắc Phase 03. Kiểm tra tên phiên, thời gian và giá trị ma trận khớp với dữ liệu được chấm. Mỗi độ dài có một [lịch phát lại](../benchmarks/workloads/) chung theo phép hoán vị lặp của cửa sổ, giữ nguyên mẫu và thứ tự cho mọi mô hình cùng độ dài. Độ dài 10, 30, 60 giây lần lượt có 6,883, 2,325, 1,124 cửa sổ test. Các lô 128 đi qua tất cả các cửa sổ. Phép đo đơn sử dụng 420 cửa sổ khác nhau. Các lần lặp đo thời gian không làm tăng cỡ mẫu thống kê của độ chính xác.
3. Mỗi công đoạn và kích thước lô làm nóng 12 lần, sau đó 420 yêu cầu đơn hoặc 180 yêu cầu lô 128. Chia sáu khối, luân phiên thứ tự công đoạn để giảm ảnh hưởng nhiệt và cache. Đồng hồ tường perf_counter_ns dùng QueryPerformanceCounter(). Giữ GC thông thường trong khối. Truy xuất chỉ số, tạo lô và so khớp đầu ra nằm ngoài khoảng bấm giờ mỗi yêu cầu.
4. Extract bắt đầu từ mảng băng thông và RTT đã căn, kết thúc ở vector đặc trưng. Predict bắt đầu từ vector có sẵn, gồm điền thiếu, chuẩn hóa cần thiết, mô hình, định tuyến và giải mã nhãn. Combined đo trực tiếp từ mảng tới nhãn trong cùng lời gọi. Không cộng các phân vị riêng để suy ra phân vị tổng.
5. Báo trung bình, độ lệch chuẩn mẫu, trung vị, p95, p99, cực trị và phân vị nội suy tuyến tính. Thông lượng bằng tổng số cửa sổ chia tổng giây tính toán trong các yêu cầu. Đơn vị ms cho toàn bộ yêu cầu, cột us_window chia trung bình theo cỡ lô. p99 của lô nhạy với một vài mẫu chậm. Không suy ra cam kết độ trễ từ máy dùng chung hoặc giả định xử lý lô tức thời.
6. Thời gian fit đo từ khởi tạo mô hình đến kết thúc học trên toàn development ở cấu hình đã khóa. Một lượt làm nóng và năm lượt đo mới. Gồm preprocessing khi fit, HDBSCAN và RF dự phòng nếu có. Không tính tìm kiếm CV, đọc dữ liệu, tạo cửa sổ, lưu tệp hay đoán trên test. Báo riêng kích thước tệp joblib đã nén mức 3.
7. CPU tiến trình dùng process_time_ns. Cột block_cpu_pct_one_core là tổng CPU chia thời gian tường của các khối × 100, bao gồm kiểm tra đầu ra và chi phí vòng lặp trong khối, khác phạm vi của đồng hồ từng yêu cầu. Bộ đếm CPU trên Windows có bước thực tế thô ở thời lượng ngắn, nhất là Dummy. Không suy diễn điện năng hoặc phần trăm toàn máy.
8. Đỉnh working set do Windows ghi đến hết suy luận và đến cuối tiến trình gồm interpreter, thư viện, dữ liệu và mô hình. Không dùng số này như kích thước riêng mô hình. Tiến trình cha lấy mẫu RSS với chu kỳ đích 10 ms, trung vị thực tế qua các tiến trình 15.43 ms. Đỉnh trong fit và từng công đoạn dùng mẫu RSS và giá trị biên, có thể bỏ sót đỉnh ngắn. Một MiB bằng 1.048.576 byte. Máy dùng chung có thể bị ảnh hưởng bởi tiến trình nền, nhiệt độ và tần số CPU.

[Thiết kế, CPU và phiên bản](../benchmarks/design.json) · [Dữ liệu thời gian gốc](../benchmarks/timings/) · [Mẫu RAM](../benchmarks/memory/) · [Mỗi khối đo](../results/latency_blocks.csv).

## Độ chính xác, độ trễ và thông lượng

Các dòng có ID khác độ dài, bộ biến hoặc cách phân loại đại diện các tải công việc khác nhau. Trong hai hình so sánh chính chỉ dùng cùng ABCD, 30 giây, cùng 2.325 cửa sổ và cùng ngân sách nested CV. Unknown được tính sai. HDBSCAN đơn lẻ thường không trả đủ nhãn, cần đọc thêm decision_coverage.

| id                               |   accuracy |   macro_f1 |   single_combined_mean_ms |   single_combined_p50_ms |   single_combined_p95_ms |   single_combined_p99_ms |   batch_windows_s |
|:---------------------------------|-----------:|-----------:|--------------------------:|-------------------------:|-------------------------:|-------------------------:|------------------:|
| fixed_binary_XGBoost_AB10        |    0.99245 |    0.99135 |                   1.41862 |                  1.28990 |                  2.03381 |                  2.63548 |       79125.33536 |
| legacy_binary_RF_A30             |    0.99871 |    0.99853 |                   3.00042 |                  2.61675 |                  5.19149 |                  6.58101 |       45349.32264 |
| binary_RF_ABCD30                 |    0.99914 |    0.99902 |                   7.24184 |                  6.28635 |                 12.81234 |                 20.89526 |       17869.32775 |
| binary_Hybrid_ABCD30             |    0.99957 |    0.99951 |                   5.07867 |                  3.93350 |                 11.40996 |                 13.08184 |        3766.15080 |
| fixed_multiclass_RF_ABCD60       |    0.98577 |    0.96550 |                   5.21672 |                  4.95995 |                  6.99950 |                  8.86570 |       16025.17956 |
| fixed_multiclass_Hybrid_ABCD60   |    0.98577 |    0.96550 |                   6.46864 |                  6.17210 |                 10.35688 |                 12.08582 |        5277.62591 |
| fixed_multiclass_XGBoost_ABCD60  |    0.98843 |    0.92890 |                   1.80436 |                  1.68910 |                  2.69195 |                  3.21795 |       35672.00704 |
| fixed_multiclass_LightGBM_ABCD60 |    0.98221 |    0.89777 |                   2.97464 |                  2.60830 |                  5.09241 |                  6.42553 |       17548.00988 |
| multiclass_RF_ABCD30             |    0.95871 |    0.89801 |                   7.15340 |                  6.73305 |                 10.55143 |                 12.47744 |       14538.25701 |
| multiclass_Hybrid_ABCD30         |    0.95871 |    0.89801 |                   9.03162 |                  7.80235 |                 14.92002 |                 19.73572 |        5573.90164 |
| hierarchical_XGBoost_ABCD30      |    0.95054 |    0.88439 |                   3.57788 |                  3.05615 |                  7.27612 |                 11.82329 |       16224.48719 |

![Độ trễ và chất lượng](../figures/benchmark/accuracy_latency.png)

[Nhị phân](../results/binary_model_comparison.csv) · [Đa lớp trực tiếp](../results/multiclass_model_comparison.csv) · [Phân cấp](../results/hierarchical_model_comparison.csv) · [Toàn bộ phân vị, thông lượng, RAM và CPU](../results/inference_benchmark.csv).

### Phân rã thời gian

| id                               |   single_extract_p50_ms |   single_predict_p50_ms |   single_combined_p50_ms |   batch_extract_p50_ms |   batch_predict_p50_ms |   batch_combined_p50_ms |   batch_combined_us_window |
|:---------------------------------|------------------------:|------------------------:|-------------------------:|-----------------------:|-----------------------:|------------------------:|---------------------------:|
| fixed_binary_XGBoost_AB10        |                  0.3406 |                  0.9297 |                   1.2899 |                 0.3666 |                 1.0431 |                  1.4961 |                    12.6382 |
| legacy_binary_RF_A30             |                  0.1898 |                  2.3495 |                   2.6168 |                 0.2605 |                 2.4148 |                  2.7942 |                    22.0510 |
| binary_RF_ABCD30                 |                  0.6434 |                  5.0389 |                   6.2864 |                 1.2584 |                 5.6008 |                  6.9930 |                    55.9618 |
| binary_Hybrid_ABCD30             |                  0.7092 |                  2.4036 |                   3.9335 |                 2.5314 |                28.3343 |                 30.9111 |                   265.5231 |
| fixed_multiclass_RF_ABCD60       |                  0.7070 |                  4.2405 |                   4.9600 |                 1.8949 |                 5.5577 |                  7.4655 |                    62.4018 |
| fixed_multiclass_Hybrid_ABCD60   |                  0.9022 |                  5.2930 |                   6.1721 |                 1.5155 |                18.6091 |                 20.6194 |                   189.4791 |
| fixed_multiclass_XGBoost_ABCD60  |                  0.7117 |                  0.8018 |                   1.6891 |                 1.5830 |                 1.6932 |                  3.2340 |                    28.0332 |
| fixed_multiclass_LightGBM_ABCD60 |                  0.8730 |                  1.4055 |                   2.6083 |                 1.8635 |                 4.9405 |                  6.9850 |                    56.9865 |
| multiclass_RF_ABCD30             |                  0.7496 |                  5.8884 |                   6.7331 |                 1.3372 |                 7.0448 |                  8.4049 |                    68.7840 |
| multiclass_Hybrid_ABCD30         |                  0.9082 |                  7.3361 |                   7.8024 |                 1.3182 |                19.4263 |                 21.1557 |                   179.4075 |
| hierarchical_XGBoost_ABCD30      |                  0.9223 |                  1.6610 |                   3.0562 |                 1.6872 |                 3.7511 |                  6.1027 |                    61.6352 |

![Ba công đoạn](../figures/benchmark/latency_stages.png)

### Huấn luyện và tài nguyên

| id                               |   model_mib |   fit_mean_s |   fit_sd_s |   fit_cpu_pct |   fit_peak_sampled_mib |   inference_peak_mib |   lifetime_peak_mib |
|:---------------------------------|------------:|-------------:|-----------:|--------------:|-----------------------:|---------------------:|--------------------:|
| fixed_binary_XGBoost_AB10        |      0.0244 |       0.3779 |     0.1010 |       99.2274 |               218.6094 |             205.5391 |            227.1445 |
| legacy_binary_RF_A30             |      0.0113 |       0.2084 |     0.0130 |       97.4551 |               200.8594 |             207.1562 |            207.1562 |
| binary_RF_ABCD30                 |      0.0288 |       0.7704 |     0.0216 |       98.5748 |               203.4453 |             213.6641 |            213.6641 |
| binary_Hybrid_ABCD30             |      3.1309 |       2.2748 |     0.1346 |       96.1605 |               210.4648 |             219.3086 |            219.3867 |
| fixed_multiclass_RF_ABCD60       |      0.2459 |       0.7792 |     0.0826 |       94.2502 |               198.3867 |             225.3125 |            225.3125 |
| fixed_multiclass_Hybrid_ABCD60   |      2.6615 |       1.5424 |     0.1395 |       99.2774 |               204.8438 |             230.1992 |            230.1992 |
| fixed_multiclass_XGBoost_ABCD60  |      0.1100 |       0.5131 |     0.0375 |       97.4510 |               201.1797 |             225.5781 |            225.5781 |
| fixed_multiclass_LightGBM_ABCD60 |      0.2463 |       0.4871 |     0.1324 |       91.7427 |               200.2148 |             225.5625 |            225.5625 |
| multiclass_RF_ABCD30             |      0.8555 |       2.2140 |     0.2705 |       95.5560 |               205.7188 |             216.9219 |            216.9219 |
| multiclass_Hybrid_ABCD30         |      3.9605 |       3.3704 |     0.0714 |       97.4466 |               211.5273 |             222.6055 |            222.6055 |
| hierarchical_XGBoost_ABCD30      |      0.1458 |       1.7345 |     0.3980 |       90.9854 |               212.6367 |             214.9922 |            217.1914 |

![Tốc độ và bộ nhớ](../figures/benchmark/resources.png)

[Chi tiết fit](../results/training_benchmark.csv). Mỗi fit có năm phép đo nên phân vị cao của fit chỉ dùng để mô tả.

## RF và Hybrid ghép cặp

Trong mỗi cặp, RF dự phòng có đúng tham số của RF độc lập. Delta là Hybrid trừ RF. Tỷ số bằng Hybrid chia RF. Tỷ số thời gian trên 1 nghĩa là chậm hơn, tỷ số thông lượng trên 1 nghĩa là nhanh hơn. Điểm định tuyến dùng tất cả cửa sổ đủ điều kiện. Các dự đoán bị cụm từ chối được RF xử lý.

Với ABCD 30 giây, HDBSCAN đơn lẻ ở tác vụ 7 lớp từ chối cả 2,325 cửa sổ. Macro F1 có điều kiện trên mẫu được nhận không xác định. Hybrid chuyển tất cả về RF. Trong bài toán nhị phân, HDBSCAN nhận 1,153/2,325 cửa sổ. Điểm cao trên phần được nhận không đại diện cho phần còn lại.

| hybrid                         |   cluster_coverage |   fallback_windows |   accuracy_delta |   macro_f1_delta |   single_p50_ratio |   batch_throughput_ratio |   size_ratio |
|:-------------------------------|-------------------:|-------------------:|-----------------:|-----------------:|-------------------:|-------------------------:|-------------:|
| binary_Hybrid_ABCD30           |           0.495914 |        1172.000000 |         0.000430 |         0.000491 |           0.625721 |                 0.210761 |   108.890444 |
| fixed_binary_Hybrid_A30        |           0.461075 |        1253.000000 |         0.000000 |         0.000000 |           1.106613 |                 0.308780 |    29.712486 |
| fixed_binary_Hybrid_AB10       |           0.043005 |        6587.000000 |         0.000000 |         0.000000 |           1.179602 |                 0.244326 |     6.066455 |
| fixed_multiclass_Hybrid_A30    |           0.301075 |        1625.000000 |         0.000000 |         0.000000 |           1.349500 |                 0.407100 |     1.805791 |
| fixed_multiclass_Hybrid_ABCD30 |           0.000000 |        2325.000000 |         0.000000 |         0.000000 |           0.994424 |                 0.375492 |     6.399128 |
| fixed_multiclass_Hybrid_ABCD60 |           0.096975 |        1015.000000 |         0.000000 |         0.000000 |           1.244388 |                 0.329333 |    10.822352 |
| multiclass_Hybrid_ABCD30       |           0.000000 |        2325.000000 |         0.000000 |         0.000000 |           1.158814 |                 0.383395 |     4.629636 |

Với ABCD 60 giây, Hybrid dùng cụm cho 9.70% mẫu và thay đổi 0 nhãn so với RF. Tỷ số trung vị độ trễ một mẫu ở hai tiến trình riêng là 1.24. Chênh lệch Macro F1 bằng +0.000000. [Cặp chính](../results/paired_hybrid_benchmark.csv) · [Chênh lệch chỉ số phân loại](../results/final_test_paired.csv).

![Định tuyến và tài nguyên](../figures/benchmark/hybrid_routing.png)

Kiểm tra bổ sung chạy hai mô hình cùng tiến trình, luân phiên thứ tự ở từng yêu cầu trên đúng đầu vào. Sau 12 lượt làm nóng dùng 180 cặp đơn và 90 cặp lô. Báo trung vị tỷ số từng cặp, khác với tỷ số hai trung vị. Phép này kiểm tra độ nhạy của kết luận với thứ tự chạy. Giữ riêng, không gộp vào số đo chính.

| hybrid                         |   paired_single_ratio |   paired_batch_ratio |
|:-------------------------------|----------------------:|---------------------:|
| binary_Hybrid_ABCD30           |                0.3411 |               2.6930 |
| fixed_binary_Hybrid_A30        |                0.6237 |               2.1806 |
| fixed_binary_Hybrid_AB10       |                1.1396 |               2.4362 |
| fixed_multiclass_Hybrid_A30    |                1.0856 |               1.9477 |
| fixed_multiclass_Hybrid_ABCD30 |                1.1388 |               2.8589 |
| fixed_multiclass_Hybrid_ABCD60 |                1.1509 |               3.0686 |
| multiclass_Hybrid_ABCD30       |                1.1188 |               2.5164 |

[Đối chứng đổi thứ tự](../results/interleaved_latency.csv) · [Toàn bộ mẫu](../results/interleaved_samples.csv).

### Vai trò của từng nhánh

Ghép 420 yêu cầu đơn với quyết định định tuyến đã lưu. Thời gian gồm cả tạo đặc trưng. Với nhị phân ABCD30, cụm xử lý 213/420 mẫu đơn nhưng chỉ 1.153/2.325 mẫu trên toàn test. Khi tỷ lệ này ở sát 50%, trung vị chung rất nhạy với mẫu đo. Mẫu cần RF dự phòng phải trả chi phí của cả hai bước. Một lô chứa cả hai nhánh có thể mất lợi thế xử lý nhanh của nhánh cụm. Ở cả bảy cặp đo luân phiên, trung vị thời gian lô Hybrid đều cao hơn RF.

| id                             | route    |   subset |   fraction |   rf_p50_ms |   hybrid_p50_ms |   hybrid_p95_ms |
|:-------------------------------|:---------|---------:|-----------:|------------:|----------------:|----------------:|
| binary_Hybrid_ABCD30           | cluster  |      213 |     0.5071 |      6.2927 |          1.6754 |          2.6861 |
| binary_Hybrid_ABCD30           | fallback |      207 |     0.4929 |      6.2640 |          7.9888 |         12.2973 |
| fixed_multiclass_Hybrid_ABCD60 | cluster  |       40 |     0.0952 |      4.9303 |          1.7823 |          2.7937 |
| fixed_multiclass_Hybrid_ABCD60 | fallback |      380 |     0.9048 |      4.9642 |          6.3159 |         10.4204 |

[Các phép đo phân theo nhánh](../results/latency_by_route.csv).

## Từ các sự kiện đã nằm trong RAM

Phát lại toàn bộ 26 phiên thành một tập lớn mỗi lượt, ba lần làm nóng, 40 lần lặp. Tổng hợp bản ghi theo giây, căn và lọc cửa sổ, trích đặc trưng rồi suy luận. Kiểm tra từng nhãn với bản test đã lưu. Đơn vị ms cho **toàn bộ tập**. Không gồm truy vấn Doris, đọc parquet, truyền dữ liệu, chờ sự kiện, hàng đợi, ghi kết quả hay tải mô hình. Đây là phép đo offline, không thay thế số liệu một mẫu ở trên hoặc thời gian thực của pipeline.

| id                             |   aggregation |   align_filter |   extract |   predict |   total_local |
|:-------------------------------|--------------:|---------------:|----------:|----------:|--------------:|
| fixed_binary_XGBoost_AB10      |        88.950 |         62.689 |     8.133 |    14.548 |       176.182 |
| fixed_multiclass_Hybrid_ABCD60 |        61.423 |         36.214 |     7.534 |    96.406 |       202.785 |
| fixed_multiclass_RF_ABCD60     |        75.657 |         46.428 |     9.940 |     7.763 |       140.398 |
| hierarchical_XGBoost_ABCD30    |        77.327 |         48.717 |    14.087 |    21.305 |       163.210 |
| legacy_binary_RF_A30           |        80.860 |         49.422 |     2.912 |     4.541 |       140.117 |
| multiclass_Hybrid_ABCD30       |        62.177 |         37.502 |     9.647 |   175.855 |       287.949 |
| multiclass_RF_ABCD30           |        63.393 |         39.352 |    10.618 |    13.263 |       129.498 |

| id                             |   raw_events |   windows |   mean_ms |   sd_ms |   p50_ms |   p95_ms |
|:-------------------------------|-------------:|----------:|----------:|--------:|---------:|---------:|
| fixed_binary_XGBoost_AB10      |       166565 |      6883 |   222.404 | 182.146 |  176.182 |  310.161 |
| fixed_multiclass_Hybrid_ABCD60 |       166565 |      1124 |   213.193 |  32.939 |  202.785 |  261.582 |
| fixed_multiclass_RF_ABCD60     |       166565 |      1124 |   150.046 |  38.488 |  140.398 |  212.248 |
| hierarchical_XGBoost_ABCD30    |       166565 |      2325 |   186.115 |  65.198 |  163.210 |  285.711 |
| legacy_binary_RF_A30           |       166565 |      2325 |   150.570 |  51.979 |  140.117 |  245.477 |
| multiclass_Hybrid_ABCD30       |       166565 |      2325 |   302.730 |  38.838 |  287.949 |  388.051 |
| multiclass_RF_ABCD30           |       166565 |      2325 |   132.525 |  17.273 |  129.498 |  155.204 |

[Chi tiết theo bước](../results/offline_replay.csv) · [Từng lần chạy](../results/offline_replay_samples.csv). Chưa đo đồng thời nhiều yêu cầu, lưu lượng vận hành hoặc tích hợp. Chưa sửa nền tảng.


## Tái lập Phase 06

Tiến trình 06_benchmark khởi chạy bench_worker riêng từng ID. Dùng cùng tệp khóa, giữ nguyên các lần đo đã có.

Seed gốc 42. Chạy tuần tự, giới hạn 1 luồng tính toán trên AMD Ryzen 7 5700U with Radeon Graphics (15.34 GiB RAM), Python 3.12.10. Phiên bản đầy đủ trong [reproducibility.json](../results/reproducibility.json) và [tệp khóa](../configs/requirements.lock). Lệnh từ thư mục gốc, dùng môi trường riêng.

~~~powershell
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/06_benchmark.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/06_collect.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/06_interleave.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/06_replay.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/06_figures.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/06_routes.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/06_report.py
~~~
