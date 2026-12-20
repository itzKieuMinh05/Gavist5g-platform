# Phase 05 · Chọn mô hình, kiểm tra overfitting và đánh giá test

**PASS** · Quyết định dùng dữ liệu development được khóa lúc 2026-12-20T13:00:02+00:00. Lần suy luận test duy nhất cho 51 cấu hình đã định trước diễn ra từ 2026-12-20T13:00:19+00:00 đến 2026-12-20T13:00:26+00:00. Kết quả dưới đây giữ nguyên lựa chọn đó. Không có thay đổi production.

**Ứng dụng.** fixed_multiclass_RF_ABCD60 dự đoán đúng 1,108/1,124 cửa sổ (98.577%), Macro F1 0.96550. Trung bình accuracy khi mỗi phiên có trọng số bằng nhau là 98.744%.

**Giới hạn quan trọng.** Chỉ 1,124/2,203 khoảng 60 giây đủ điều kiện (51.02%), chứa 81.77% số giây đã ghi. Netflix chỉ có 3 cửa sổ qua ngưỡng trong 154 khoảng ứng viên. PrimeVideo có 19 cửa sổ từ một phiên. Trong 16 lỗi, 14 lỗi là nhầm giữa các trò chơi. Không thể dùng mức 98,58% để suy ra chất lượng trên phần thời gian đã bị loại.

**Hai nhóm.** fixed_binary_XGBoost_AB10 đạt 99.245%, Macro F1 0.99135. Đối chứng RF với đúng 30 cây sâu 5, năm đặc trưng cũ và cách chia mới đạt 2,322/2,325 (99.8710%). Đợt cũ có 1.114 cửa sổ test. Không đối chiếu hai tỷ lệ như phép đo trên cùng mẫu.

## Cách chọn trước test

Trong các cấu hình đủ nhãn và đủ 86 phiên, giữ những phương án có Macro F1 trung bình bốn fold cách đỉnh tối đa 0,01. Ưu tiên cửa sổ ngắn, sau đó xét chi phí trên development trong biên 5% quanh mức thấp nhất. Chọn Macro F1 cao nhất trong nhóm đó. [Quy tắc đã đăng ký](evaluation_protocol.md) · [Quyết định trước test](pretest_decision.md) · [Điểm xếp hạng](../results/selection_ranking.csv) · [Khóa và hash](../configs/model_lock.json) · [Biên bản suy luận](../evaluation/test_pass.json).

| scope        | id                          |   val_macro_f1 |       sd |   gap_to_leader |   dev_us_per_window |
|:-------------|:----------------------------|---------------:|---------:|----------------:|--------------------:|
| binary       | fixed_binary_XGBoost_AB10   |       0.989905 | 0.003427 |        0.009893 |           11.017188 |
| multiclass   | fixed_multiclass_RF_ABCD60  |       0.926682 | 0.035011 |        0.000000 |           72.031250 |
| hierarchical | hierarchical_XGBoost_ABCD30 |       0.911405 | 0.046252 |        0.000000 |           46.773438 |
| application  | fixed_multiclass_RF_ABCD60  |       0.926682 | 0.035011 |        0.000000 |           72.031250 |

Scope application xét chung phương pháp trực tiếp và phân cấp. Cột dev_us_per_window dùng 21 batch development cỡ 128 sau khi làm nóng, đo từ ma trận giây đã căn tới nhãn. Cột này dùng cho lựa chọn. Benchmark kiểm soát ở Phase 06 đo lại cả phân vị và tải một mẫu.

## Kết quả development cần đọc cùng test

Ở 30 giây, RF cố định cho 7 lớp có Macro F1 trung bình 0.8210 với năm biến ban đầu, 0.8495 khi mở rộng băng thông, 0.5430 cho RTT kèm số giây hợp lệ, 0.8785 khi kết hợp và 0.9088 với thêm đặc trưng thời gian. Kết quả có thể phụ thuộc mạnh vào phiên và độ phủ. Xem [kiểm tra trên development](development_diagnostics.md) và [phân tích cơ chế nhị phân](binary_mechanism.md), gồm phép bỏ cả hai phía của tín hiệu chồng lấn, so cách chia, xáo nhãn, phép đổi môi trường và thử các nhóm theo thời gian.

![So sánh ablation](../figures/learning_curves/ablation_30s.png)

![Quan sát và độ phủ](../figures/learning_curves/window_tradeoff.png)

![Đường học Macro F1](../figures/learning_curves/sessions_macro_f1.png)

[Đường học accuracy](../figures/learning_curves/sessions_accuracy.png) · [Đường kiểm tra độ phức tạp RF](../figures/learning_curves/validation_rf.png).

## Test theo 20 nhóm thu, 26 phiên

Chọn trước khi chấm. Các đối chứng dưới đây hỗ trợ giải thích cơ chế. Các dòng khác trong [bảng đầy đủ](../results/final_test_metrics.csv) giữ nguyên trạng thái đối chứng dù đạt điểm cao. Mỗi hàng quy về đúng cửa sổ đạt điều kiện của độ dài đó. So sánh hai độ dài không phải so trên cùng tập cửa sổ.

| id                          |   width_s |   windows |   correct |   accuracy |   balanced_accuracy |   macro_f1 |   weighted_f1 |
|:----------------------------|----------:|----------:|----------:|-----------:|--------------------:|-----------:|--------------:|
| fixed_binary_XGBoost_AB10   |        10 |      6883 |      6831 |   0.992445 |            0.993604 |   0.991354 |      0.992462 |
| fixed_multiclass_RF_ABCD60  |        60 |      1124 |      1108 |   0.985765 |            0.981525 |   0.965501 |      0.985888 |
| hierarchical_XGBoost_ABCD30 |        30 |      2325 |      2210 |   0.950538 |            0.911043 |   0.884394 |      0.954333 |
| legacy_binary_RF_A30        |        30 |      2325 |      2322 |   0.998710 |            0.998355 |   0.998527 |      0.998709 |
| binary_RF_ABCD30            |        30 |      2325 |      2323 |   0.999140 |            0.998674 |   0.999018 |      0.999139 |
| binary_Hybrid_ABCD30        |        30 |      2325 |      2324 |   0.999570 |            0.999337 |   0.999509 |      0.999570 |
| multiclass_RF_ABCD30        |        30 |      2325 |      2229 |   0.958710 |            0.915171 |   0.898012 |      0.960858 |
| multiclass_Hybrid_ABCD30    |        30 |      2325 |      2229 |   0.958710 |            0.915171 |   0.898012 |      0.960858 |

Balanced accuracy là trung bình recall của các nhãn thật. Weighted F1 dùng số cửa sổ thật của từng lớp. Unknown vẫn được tính là sai và xuất hiện ở cột riêng trong ma trận. Đánh giá độc lập với nhóm thu dùng huấn luyện. Đây là holdout nội bộ, bao gồm dữ liệu từng vào kiểm toán công thức cũ. Để xác nhận bên ngoài cần đợt thu mới.

### Độ bất định theo nhóm

Phân vị 95% từ 2.000 lần resample 20 nhóm thu có hoàn lại. Mọi file và cửa sổ trong nhóm đi cùng nhau. Accuracy dùng mọi lần. Macro F1 chỉ lấy mẫu có đủ nhãn thật nên khoảng của nó có điều kiện. Complete_draws là số lần như vậy. Chỉ có một nhóm PrimeVideo, hai nhóm Netflix. Kết quả gần 1 và khoảng hẹp hay suy biến không chứng minh lỗi tương lai bằng 0. Không bao gồm biến thiên từ chọn mô hình hoặc huấn luyện lại.

| id                          |   accuracy_low |   accuracy_high |   macro_f1_low |   macro_f1_high |   complete_draws |   groups_with_errors |
|:----------------------------|---------------:|----------------:|---------------:|----------------:|-----------------:|---------------------:|
| fixed_binary_XGBoost_AB10   |       0.989402 |        0.995129 |       0.982678 |        0.994668 |             2000 |                   11 |
| fixed_multiclass_RF_ABCD60  |       0.973781 |        0.994007 |       0.905773 |        0.990176 |              918 |                    9 |
| hierarchical_XGBoost_ABCD30 |       0.901840 |        0.975898 |       0.800641 |        0.951862 |              918 |                   15 |
| legacy_binary_RF_A30        |       0.996726 |        1.000000 |       0.996178 |        1.000000 |             2000 |                    2 |
| binary_RF_ABCD30            |       0.997899 |        1.000000 |       0.997666 |        1.000000 |             2000 |                    2 |
| binary_Hybrid_ABCD30        |       0.998545 |        1.000000 |       0.998508 |        1.000000 |             2000 |                    1 |
| multiclass_RF_ABCD30        |       0.921007 |        0.978196 |       0.831189 |        0.950183 |              918 |                   15 |
| multiclass_Hybrid_ABCD30    |       0.921007 |        0.978196 |       0.831189 |        0.950183 |              918 |                   15 |

Độ phủ và góc nhìn mỗi phiên. Window_coverage có mẫu số gồm cả các khoảng rỗng. Signal_coverage là phần giây có bản ghi nằm trong cửa sổ được giữ. Mean_session_accuracy lấy trung bình accuracy qua các phiên. Session_weighted_macro_f1 cho mỗi cửa sổ trọng số 1/số cửa sổ của phiên. Session_vote_accuracy cho mỗi phiên một phiếu đa số trên toàn phiên, chọn nhãn đầu theo thứ tự chữ khi hòa. Bỏ phiếu cần quan sát cả phiên, không phù hợp để báo độ trễ trực tuyến.

| id                          |   window_coverage |   signal_coverage |   mean_session_accuracy |   session_weighted_macro_f1 |   session_vote_accuracy |   session_vote_ties |   worst_session_accuracy |
|:----------------------------|------------------:|------------------:|------------------------:|----------------------------:|------------------------:|--------------------:|-------------------------:|
| fixed_binary_XGBoost_AB10   |           0.52570 |           0.87519 |                 0.99407 |                     0.99407 |                 1.00000 |                   0 |                  0.97744 |
| fixed_multiclass_RF_ABCD60  |           0.51021 |           0.81767 |                 0.98744 |                     0.98470 |                 1.00000 |                   0 |                  0.90909 |
| hierarchical_XGBoost_ABCD30 |           0.53058 |           0.84004 |                 0.91780 |                     0.89938 |                 0.92308 |                   0 |                  0.33333 |
| legacy_binary_RF_A30        |           0.53058 |           0.84004 |                 0.99891 |                     0.99891 |                 1.00000 |                   0 |                  0.98276 |
| binary_RF_ABCD30            |           0.53058 |           0.84004 |                 0.99911 |                     0.99911 |                 1.00000 |                   0 |                  0.98276 |
| binary_Hybrid_ABCD30        |           0.53058 |           0.84004 |                 0.99977 |                     0.99977 |                 1.00000 |                   0 |                  0.99408 |
| multiclass_RF_ABCD30        |           0.53058 |           0.84004 |                 0.93622 |                     0.92416 |                 1.00000 |                   0 |                  0.56338 |
| multiclass_Hybrid_ABCD30    |           0.53058 |           0.84004 |                 0.93622 |                     0.92416 |                 1.00000 |                   0 |                  0.56338 |

### Theo ứng dụng của phương án chính

| application   |   sessions |   candidates |   kept |   empty |   window_coverage |   signal_coverage |
|:--------------|-----------:|-------------:|-------:|--------:|------------------:|------------------:|
| Crave         |          3 |          234 |    101 |       0 |           0.43162 |           0.53120 |
| LOL           |          7 |          543 |    475 |      53 |           0.87477 |           0.99406 |
| Netflix       |          2 |          154 |      3 |       0 |           0.01948 |           0.04983 |
| PrimeVideo    |          1 |           55 |     19 |       0 |           0.34545 |           0.43143 |
| TFT           |          3 |          212 |    207 |       1 |           0.97642 |           0.99562 |
| VAL           |          3 |          117 |    105 |       5 |           0.89744 |           0.99074 |
| YouTube       |          7 |          888 |    214 |      10 |           0.24099 |           0.39960 |

Kiểm tra bổ sung ở development, giữ nguyên RF và đặc trưng ABCD 60 giây. Khi chấm tất cả khoảng có ít nhất một giây, RF học với ngưỡng chính đạt Macro F1 gộp 0.8210. Nếu học cả khoảng thưa, Macro F1 đạt 0.9320 trên chính mẫu đó. Đây là giả thuyết cho đợt xác nhận mới. Không có dự đoán test cho quy tắc hạ ngưỡng. [Kết quả theo độ phủ](../results/coverage_sensitivity.csv).

| label      |   sessions |   groups |   support |   precision |   recall |      f1 |   mean_session_recall |
|:-----------|-----------:|---------:|----------:|------------:|---------:|--------:|----------------------:|
| Crave      |          3 |        3 | 101.00000 |     1.00000 |  1.00000 | 1.00000 |               1.00000 |
| LOL        |          7 |        3 | 475.00000 |     0.99574 |  0.98526 | 0.99048 |               0.98265 |
| Netflix    |          2 |        2 |   3.00000 |     0.75000 |  1.00000 | 0.85714 |               1.00000 |
| PrimeVideo |          1 |        1 |  19.00000 |     1.00000 |  0.94737 | 0.97297 |               0.94737 |
| TFT        |          3 |        3 | 207.00000 |     0.94470 |  0.99034 | 0.96698 |               0.99223 |
| VAL        |          3 |        3 | 105.00000 |     1.00000 |  0.95238 | 0.97561 |               0.96069 |
| YouTube    |          7 |        6 | 214.00000 |     0.99533 |  0.99533 | 0.99533 |               0.99839 |

![Ma trận ứng dụng](../figures/learning_curves/test_application_confusion.png)

Các hướng nhầm có nhiều cửa sổ nhất.

| actual     | prediction   |   count |   row_fraction |
|:-----------|:-------------|--------:|---------------:|
| LOL        | TFT          |       7 |        0.01474 |
| VAL        | TFT          |       5 |        0.04762 |
| TFT        | LOL          |       2 |        0.00966 |
| PrimeVideo | YouTube      |       1 |        0.05263 |
| YouTube    | Netflix      |       1 |        0.00467 |

Các nhóm có nhiều lỗi nhất. Một lỗi lặp lại trong một lượt đo dài có thể thay đổi mạnh điểm theo cửa sổ.

| group   |   windows |   errors |   sessions | classes   |
|:--------|----------:|---------:|-----------:|:----------|
| G003    |       171 |        5 |          3 | LOL       |
| G044    |        44 |        4 |          1 | VAL       |
| G001    |       259 |        1 |          3 | LOL       |
| G014    |        37 |        1 |          1 | VAL       |

![Điểm từng phiên](../figures/learning_curves/test_session_accuracy.png)

[Theo lớp](../results/final_test_classes.csv) · [Theo phiên](../results/final_test_sessions.csv) · [Ma trận đầy đủ](../results/final_test_confusion.csv) · [Dự đoán đã niêm phong](../evaluation/test/).

## Kiểm tra độ nhạy của kết luận

Loại khỏi phép chấm các cửa sổ có quỹ đạo byte giống hoặc sát với development theo ngưỡng 1% của Phase 03, giữ nguyên dự đoán. Đây là kiểm tra trùng tín hiệu thô, không chứng minh bản ghi chung nguồn. Bảng sau là các cấu hình đã chọn.

| id                          |   removed |   retained |   removed_correct |   accuracy |   macro_f1 |
|:----------------------------|----------:|-----------:|------------------:|-----------:|-----------:|
| fixed_binary_XGBoost_AB10   |        11 |       6872 |                10 |   0.992579 |   0.991493 |
| hierarchical_XGBoost_ABCD30 |         0 |       2325 |                 0 |   0.950538 |   0.884394 |
| fixed_multiclass_RF_ABCD60  |         0 |       1124 |                 0 |   0.985765 |   0.965501 |

Gỡ từng nhóm thu khỏi phép chấm và giữ nguyên mô hình. Cột complete đếm số lần còn đủ nhãn để tính Macro F1.

| id                          |   min_acc |   max_acc |   complete |   min_f1 |   max_f1 |
|:----------------------------|----------:|----------:|-----------:|---------:|---------:|
| fixed_binary_XGBoost_AB10   |  0.991394 |  0.993048 |         20 | 0.990038 | 0.992565 |
| fixed_multiclass_RF_ABCD60  |  0.982659 |  0.988889 |         19 | 0.938291 | 0.985948 |
| hierarchical_XGBoost_ABCD30 |  0.944137 |  0.968057 |         19 | 0.835068 | 0.943316 |

[Kiểm tra va chạm](../results/final_test_collision_sensitivity.csv) · [Độ nhạy theo nhóm](../results/final_test_group_influence.csv).

### Phân cấp và định tuyến

Sai ở tầng đầu đảm bảo sai nhãn ứng dụng. Các lỗi còn lại đến từ mô hình con khi nhánh đúng. Phân rã từ nhãn dự đoán, không dùng nhãn thật khi suy luận.

| id                                 |   windows |   gate_errors |   gate_error_fraction |   child_errors_with_right_gate |   wrong_total |
|:-----------------------------------|----------:|--------------:|----------------------:|-------------------------------:|--------------:|
| fixed_hierarchical_LightGBM_ABCD30 |      2325 |             1 |                0.0004 |                            105 |           106 |
| fixed_hierarchical_XGBoost_ABCD30  |      2325 |             1 |                0.0004 |                            110 |           111 |
| hierarchical_DecisionTree_ABCD30   |      2325 |             9 |                0.0039 |                            198 |           207 |
| hierarchical_Dummy_ABCD30          |      2325 |          1571 |                0.6757 |                            298 |          1869 |
| hierarchical_KNN_ABCD30            |      2325 |             0 |                0.0000 |                            108 |           108 |
| hierarchical_LightGBM_ABCD30       |      2325 |             1 |                0.0004 |                            105 |           106 |
| hierarchical_Logistic_ABCD30       |      2325 |             0 |                0.0000 |                            247 |           247 |
| hierarchical_RF_ABCD30             |      2325 |             2 |                0.0009 |                            104 |           106 |
| hierarchical_SVM_ABCD30            |      2325 |             0 |                0.0000 |                            223 |           223 |
| hierarchical_XGBoost_ABCD30        |      2325 |             1 |                0.0004 |                            114 |           115 |

Coverage trong bảng dưới là tỷ lệ phát nhãn trên các cửa sổ đủ điều kiện. Cluster_coverage là tỷ lệ do nhánh cụm quyết định. Cụm bị từ chối có thể rơi vào RF. HDBSCAN đơn lẻ có thể trả Unknown. Noise không được gán nhãn bất thường.

| id                             |   windows |   routed |   fallback |   unknown |   coverage |   cluster_coverage |   accepted_macro_f1 |
|:-------------------------------|----------:|---------:|-----------:|----------:|-----------:|-------------------:|--------------------:|
| binary_HDBSCAN_ABCD30          |      2325 |     1153 |          0 |      1172 |   0.495914 |           0.495914 |            1.000000 |
| binary_Hybrid_ABCD30           |      2325 |     1153 |       1172 |         0 |   1.000000 |           0.495914 |            0.999509 |
| fixed_binary_Hybrid_A30        |      2325 |     1072 |       1253 |         0 |   1.000000 |           0.461075 |            0.999018 |
| fixed_binary_Hybrid_AB10       |      6883 |      296 |       6587 |         0 |   1.000000 |           0.043005 |            0.991517 |
| fixed_multiclass_Hybrid_A30    |      2325 |      700 |       1625 |         0 |   1.000000 |           0.301075 |            0.785931 |
| fixed_multiclass_Hybrid_ABCD30 |      2325 |        0 |       2325 |         0 |   1.000000 |           0.000000 |            0.892213 |
| fixed_multiclass_Hybrid_ABCD60 |      1124 |      109 |       1015 |         0 |   1.000000 |           0.096975 |            0.965501 |
| multiclass_HDBSCAN_ABCD30      |      2325 |        0 |          0 |      2325 |   0.000000 |           0.000000 |          nan        |
| multiclass_Hybrid_ABCD30       |      2325 |        0 |       2325 |         0 |   1.000000 |           0.000000 |            0.898012 |

Chênh lệch trên cùng mẫu bằng phương án sau trừ phương án trước. Bootstrap theo nhóm ghép cặp.

| baseline                  | alternative                 |   improved |   lost |   delta_accuracy |   delta_macro_f1 |   macro_delta_low |   macro_delta_high |
|:--------------------------|:----------------------------|-----------:|-------:|-----------------:|-----------------:|------------------:|-------------------:|
| binary_RF_ABCD30          | binary_Hybrid_ABCD30        |          1 |      0 |         0.000430 |         0.000491 |          0.000000 |           0.001679 |
| multiclass_RF_ABCD30      | hierarchical_XGBoost_ABCD30 |         15 |     34 |        -0.008172 |        -0.013618 |         -0.057128 |           0.009757 |
| multiclass_XGBoost_ABCD30 | hierarchical_XGBoost_ABCD30 |         15 |     13 |         0.000860 |         0.000362 |         -0.024391 |           0.009552 |
| multiclass_RF_ABCD30      | multiclass_Hybrid_ABCD30    |          0 |      0 |         0.000000 |         0.000000 |          0.000000 |           0.000000 |

[Định tuyến](../results/final_test_routing.csv) · [Lỗi phân cấp](../results/final_test_hierarchy.csv) · [Đối chiếu ghép cặp](../results/final_test_paired.csv).

## Giới hạn và trạng thái

Đã chạy đủ lưới và kiểm tra độ nhạy trên development. Bảy ứng dụng có thật, không bổ sung Apple TV. Tín hiệu Crave còn rủi ro về nguồn. Một số ứng dụng chỉ xuất hiện ở một miền. Không có cách kiểm tra đủ bảy lớp trên một miền hoàn toàn mới hoặc qua một mốc thời gian chung. Điểm theo cửa sổ không phản ánh các khoảng rỗng hay rớt bản ghi. Việc xét nhiều ứng viên có thể làm điểm tốt nhất trên CV lạc quan. Chỉ dùng bộ ước lượng đã khóa cho các bước tiếp theo. Chưa chấp thuận đưa mô hình vào nền tảng.


## Tái lập Phase 05

Chạy trong thư mục thí nghiệm mới, giữ nguyên các tệp đã khóa của lần đo hiện tại.

Seed gốc 42. Chạy tuần tự, giới hạn 1 luồng tính toán trên AMD Ryzen 7 5700U with Radeon Graphics (15.34 GiB RAM), Python 3.12.10. Phiên bản đầy đủ trong [reproducibility.json](../results/reproducibility.json) và [tệp khóa](../configs/requirements.lock). Lệnh từ thư mục gốc, dùng môi trường riêng.

~~~powershell
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/ablate.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_preflight.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_collect.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_diagnostics.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_coverage.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_robustness.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_explain.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_dev_report.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_lock.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_test.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_metrics.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_figures.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_report.py
~~~
