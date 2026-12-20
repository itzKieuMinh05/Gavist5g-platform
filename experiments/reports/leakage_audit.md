# Phase 02 · Kiểm tra rò rỉ giữa các phiên

**PASS sau xử lý**. Đã đóng băng dữ liệu nghiên cứu với 112 phiên, 96 nhóm thu. Chưa đánh giá mô hình mới trên test. [Giao thức đã khóa](evaluation_protocol.md).

## Vấn đề của cách chia cũ

Trên bản chụp Doris hiện tại, tên file giữa train và test cũ không trùng. Tuy nhiên, có 9 nhóm phụ thuộc tiềm tàng nằm cả hai phía. Trong 10 cặp khác nhãn Crave–YouTube, 4 cặp bị chia tách. Cả 64,057 bản ghi Crave đều có đối ứng trong 10 file YouTube lớn hơn khi so cùng thời gian, byte, giao thức, org, country, region, city, connection. Phép ghép giữ số lần xuất hiện, mỗi dòng chỉ được khớp một lần. Nếu yêu cầu cả RTT thì chỉ 315 dòng khớp. Tương quan tổng byte trên giây chung của từng cặp nằm trong khoảng 0.999992–0.999999. Điều này cho thấy cùng tín hiệu lưu lượng có thể mang hai nhãn. Không đủ dữ liệu để xác định nguyên nhân hay xác nhận ứng dụng bằng gói tin.

Loại 10 file YouTube chứa toàn bộ tín hiệu Crave. Giữ file Crave hẹp hơn như giả định làm việc, không sửa Doris. Cần kiểm tra nguồn nhãn và đối chứng bỏ cả hai bên. Quy tắc gom các cặp cùng giờ hoặc cùng phiên chơi Global có thể gộp cả các bản ghi độc lập. Xem [giao giữa phiên](../results/capture_overlap.csv) và [liên kết nhóm](../results/group_edges.csv).

| check                                 |   count | status             |
|:--------------------------------------|--------:|:-------------------|
| duplicate_event_ids                   |       0 | PASS               |
| duplicate_kafka_positions             |       0 | PASS               |
| same_file_sha256                      |       0 | PASS               |
| same_ordered_time_length_artt         |       0 | PASS               |
| legacy_file_overlap                   |       0 | PASS               |
| legacy_dependent_groups_across_split  |       9 | RISK               |
| cross_label_session_containments      |      10 | EXCLUDED_SUPERSETS |
| contained_events_excluding_RTT        |   64057 | EXCLUDED_SUPERSETS |
| legacy_cross_label_pairs_across_split |       4 | RISK               |
| active_group_overlap                  |       0 | PASS               |
| active_content_conflicts              |       0 | PASS               |
| outer_cv_group_overlap                |       0 | PASS               |
| legacy_recomputed_5_feature_windows   |   13104 | PASS               |
| inner_cv_group_overlap                |       0 | PASS               |

## Kiểm tra trực tiếp trên chuỗi 30 giây

So cả vị trí giây thiếu. Gần trùng nghĩa là tỉ số (byte + 1) lớn hơn chia nhỏ hơn ≤1,01 tại mọi giây. Với năm thống kê cũng dùng ngưỡng 1% theo từng thành phần, cộng 1e-10 để xử lý 0. Số gần trùng bao gồm số trùng hệt.

| comparison       | check                     |   train_windows |   evaluation_windows |   matched_pairs |   matched_train_windows |
|:-----------------|:--------------------------|----------------:|---------------------:|----------------:|------------------------:|
| legacy_full      | trajectory_exact          |           10788 |                 2316 |              99 |                      99 |
| legacy_full      | trajectory_near_inclusive |           10788 |                 2316 |             143 |                     143 |
| legacy_full      | 5_stats_exact             |           10788 |                 2316 |              99 |                      99 |
| legacy_full      | 5_stats_near_inclusive    |           10788 |                 2316 |             257 |                     237 |
| new_locked_blind | trajectory_exact          |            9416 |                 2325 |               0 |                       0 |
| new_locked_blind | trajectory_near_inclusive |            9416 |                 2325 |               0 |                       0 |
| new_locked_blind | 5_stats_exact             |            9416 |                 2325 |               0 |                       0 |
| new_locked_blind | 5_stats_near_inclusive    |            9416 |                 2325 |              38 |                      36 |

Còn 38 cặp thống kê gần nhau giữa development và test, song không có chuỗi gần trùng theo quy tắc trên. Sau xử lý, cả bốn fold ngoài đều có 0 cặp chuỗi gần trùng. Kiểm tra trùng là kiểm tra toàn vẹn mù, không dùng accuracy test. [Chi tiết](../results/window_duplicate_checks.csv). Bỏ các nhóm có họ hàng trong train khỏi phép chấm cũ để phân tích độ nhạy, RF đúng 1.203/1.203 trên 15 phiên còn lại. Việc bỏ phiên làm thay đổi thành phần mẫu và không phải ước lượng tác động nhân quả. Không thể kết luận lỗi này xuất hiện trong 53 phiên lịch sử vì thiếu manifest.

## Hỗ trợ theo lớp

| split       | application   |   sessions |   groups |   global_sessions |   local_sessions |
|:------------|:--------------|-----------:|---------:|------------------:|-----------------:|
| development | ALL           |         86 |       76 |                27 |               59 |
| development | Crave         |          7 |        7 |                 0 |                7 |
| development | LOL           |         13 |       11 |                 5 |                8 |
| development | Netflix       |         10 |       10 |                 0 |               10 |
| development | PrimeVideo    |         10 |       10 |                 0 |               10 |
| development | TFT           |         11 |        9 |                 5 |                6 |
| development | VAL           |          9 |        6 |                 6 |                3 |
| development | YouTube       |         26 |       24 |                11 |               15 |
| test        | ALL           |         26 |       20 |                12 |               14 |
| test        | Crave         |          3 |        3 |                 0 |                3 |
| test        | LOL           |          7 |        3 |                 6 |                1 |
| test        | Netflix       |          2 |        2 |                 0 |                2 |
| test        | PrimeVideo    |          1 |        1 |                 0 |                1 |
| test        | TFT           |          3 |        3 |                 1 |                2 |
| test        | VAL           |          3 |        3 |                 2 |                1 |
| test        | YouTube       |          7 |        6 |                 3 |                4 |

## Tín hiệu và đối chứng âm trên development

| task       | control      |   accuracy |   macro_f1 |   macro_f1_low |   macro_f1_high |
|:-----------|:-------------|-----------:|-----------:|---------------:|----------------:|
| binary     | prior        |     0.5974 |     0.3740 |         0.3132 |          0.4251 |
| binary     | mean_stump   |     0.9958 |     0.9956 |         0.9904 |          0.9990 |
| binary     | limited_tree |     0.9983 |     0.9982 |         0.9964 |          0.9995 |
| binary     | legacy_RF    |     0.9987 |     0.9987 |         0.9973 |          0.9997 |
| multiclass | prior        |     0.3951 |     0.0809 |         0.0562 |          0.0997 |
| multiclass | mean_stump   |     0.5303 |     0.2130 |         0.1556 |          0.2840 |
| multiclass | limited_tree |     0.8831 |     0.7538 |         0.7151 |          0.7711 |
| multiclass | legacy_RF    |     0.8929 |     0.7723 |         0.7359 |          0.7867 |

Con số trên là dự đoán gộp ngoài fold cho 9.416 cửa sổ. Khoảng bootstrap theo nhóm được mô tả trong giao thức. Cây một ngưỡng chỉ dùng mean_mbps vẫn đạt 99.58%. Điều này giải thích tại sao hai nhóm dịch vụ có thể dễ tách, trong khi bài toán bảy ứng dụng khó hơn.

Xáo nhãn nguyên nhóm 50 lần cho cây sâu 5, tối thiểu 15 mẫu/lá. Macro F1 ngoài fold giảm rõ so với đối chứng cùng mô hình.

| task       |   mean |    std |    max |
|:-----------|-------:|-------:|-------:|
| binary     | 0.4621 | 0.0834 | 0.7202 |
| multiclass | 0.1099 | 0.0377 | 0.2539 |

## Tín hiệu đại diện cho nhãn

RF 60 cây, độ sâu 5, mã hóa từ điển chỉ fit trên phiên train. Mỗi phiên cho một mẫu. Protocol và org_all dùng tỷ lệ sự kiện theo giá trị trong phiên. Geography và access_operator dùng chỉ dấu mạng truy cập của file. Không so trực tiếp điểm trên phiên với điểm trên cửa sổ.

| task       | proxy            |   sessions |   accuracy |   macro_f1 |
|:-----------|:-----------------|-----------:|-----------:|-----------:|
| binary     | geography        |         86 |     0.6860 |     0.6147 |
| binary     | access_operator  |         86 |     0.6744 |     0.6052 |
| binary     | scope_connection |         86 |     0.8721 |     0.8691 |
| binary     | protocol         |         86 |     0.9767 |     0.9757 |
| binary     | org_all          |         86 |     1.0000 |     1.0000 |
| multiclass | geography        |         86 |     0.3256 |     0.1393 |
| multiclass | access_operator  |         86 |     0.3140 |     0.1353 |
| multiclass | scope_connection |         86 |     0.3721 |     0.1953 |
| multiclass | protocol         |         86 |     0.7558 |     0.7224 |
| multiclass | org_all          |         86 |     0.8140 |     0.7891 |

Tên tổ chức có thể chứa Riot Games, Netflix hoặc Google, đủ để phân biệt dịch vụ trong mẫu. Vì vậy loại các cột này khỏi mọi ứng viên. RTT vẫn có thể phản ánh vị trí mạng và giao thức, cần ablation và đánh giá miền mới.

## Miền chưa thấy

| unseen_value   | task       |   evaluated_sessions | classes             |   accuracy |   macro_f1 |
|:---------------|:-----------|---------------------:|:--------------------|-----------:|-----------:|
| Global         | binary     |                   27 | LOL|TFT|VAL|YouTube |     0.9978 |     0.9978 |
| Global         | multiclass |                   27 | LOL|TFT|VAL|YouTube |     0.9585 |     0.9309 |
| Local          | binary     |                   32 | LOL|TFT|VAL|YouTube |     0.9988 |     0.9988 |
| Local          | multiclass |                   32 | LOL|TFT|VAL|YouTube |     0.9348 |     0.9209 |

Chỉ bốn ứng dụng chung cho Local và Global. [Tệp kết quả](../results/domain_baseline.csv) ghi cả quốc gia, operator, connection, các nhóm bị loại và trường hợp không khả thi. Không suy rộng điểm bốn lớp sang bảy lớp. Không có phiên Apple TV. Những dòng org mang tên Apple không xác lập ứng dụng.


## Tái lập Phase 02



Seed gốc 42. Chạy tuần tự, giới hạn 1 luồng tính toán trên AMD Ryzen 7 5700U with Radeon Graphics (15.34 GiB RAM), Python 3.12.10. Phiên bản đầy đủ trong [reproducibility.json](../results/reproducibility.json) và [tệp khóa](../configs/requirements.lock). Lệnh từ thư mục gốc, dùng môi trường riêng.

~~~powershell
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/02_split.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/02_leakage.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/02_domains.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/02_report.py
~~~
