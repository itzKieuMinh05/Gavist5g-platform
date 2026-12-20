# Phase 04 · Phân loại trực tiếp và phân cấp

**PASS**. 28 cấu hình theo họ mô hình và tác vụ được lưu, kiểm tra nạp lại và đối chiếu dự đoán. 9.416 cửa sổ từ 86 phiên development, 76 nhóm. Mỗi cửa sổ là validation đúng một lần cho mỗi họ. Kết quả dưới đây chỉ mô tả kiểm định chéo, chưa dùng test để chọn mô hình.

![So sánh nested CV](../figures/validation/model_comparison.png)

## Thiết kế

Cùng bộ ABCD 31 biến, cửa sổ 30 s. Bốn fold ngoài, ba fold trong. Mỗi họ thử hai cấu hình, Dummy một cấu hình, định tuyến ba cặp ngưỡng. Chọn Macro F1 trung bình trên validation bên trong. Fit lại bằng train ngoài. Mô hình thí nghiệm trên toàn development chọn theo trung bình 12 lượt bên trong. Điểm CV đánh giá quy trình chọn, có thể bao gồm bộ tham số khác nhau giữa fold. [Ngân sách tìm kiếm](../configs/phase04_search.json) · [Tham số refit](../configs/phase04_refits.json).

- Điền thiếu bằng trung vị trong train của từng bước. Logistic L2, KNN khoảng cách Euclid và SVM RBF được chuẩn hóa. Cây quyết định giới hạn độ sâu và số mẫu/lá. RF lấy 80% số mẫu mỗi cây với trọng số cân bằng. Không tạo thêm mẫu.
- Boosting dùng L1/L2, giới hạn độ sâu, lấy mẫu hàng và cột, tối đa 110 vòng. Dừng sớm sau 12 vòng không cải thiện theo loss chỉ trên validation trong. Dùng trung vị vòng tốt cho mỗi tầng khi fit lại, không truyền validation ngoài vào fit.
- Phân cấp dùng cùng họ ở cả ba mô hình con. Tầng một dự đoán nhóm. Hai nhánh huấn luyện riêng theo nhãn nhóm train, không nhận nhóm thật khi dự đoán. Bảng oracle dùng nhãn nhóm thật chỉ để đo tổn thất do tầng đầu trong bước phân tích.
- HDBSCAN học trên tối đa 6.000 cửa sổ train lấy ngẫu nhiên không hoàn lại, min_cluster_size 60, min_samples 10. StandardScaler, imputer và phân bố nhãn từng cụm chỉ dùng tập này. Trên validation dùng approximate_predict và xét purity/membership. Ba cặp ngưỡng lần lượt là 0,90/0,50, 0,98/0,75 và 0,995/0,90. Nhánh RF trong Hybrid dùng cấu hình RF tốt nhất của cùng fold trong và học toàn train. Khi cụm không đạt ngưỡng, Hybrid dùng RF cho mọi trường hợp. Phiên bản chỉ cụm trả Unknown. Không có ground truth bất thường để gọi noise là lỗi.
- Ở 30 giây, chỉ 6 nhóm development cho VAL và có fold chỉ còn một phiên validation thuộc lớp này. Netflix chỉ giữ 150 cửa sổ. Chưa có chuỗi độc lập dày, đa dạng thiết bị cho từng lớp, nên không huấn luyện CNN hoặc GRU. Tất cả thư viện cần cho tám họ mô hình và HDBSCAN đều cài đặt được.

## Trung bình bốn fold ngoài

| task         | model        |   val_accuracy |   val_macro_f1 |   val_macro_f1_sd |   f1_gap |   coverage |
|:-------------|:-------------|---------------:|---------------:|------------------:|---------:|-----------:|
| binary       | Hybrid       |        0.99980 |        0.99978 |           0.00025 |  0.00003 |    1.00000 |
| binary       | LightGBM     |        0.99969 |        0.99969 |           0.00039 |  0.00031 |    1.00000 |
| binary       | XGBoost      |        0.99956 |        0.99954 |           0.00034 |  0.00028 |    1.00000 |
| binary       | RF           |        0.99947 |        0.99943 |           0.00017 |  0.00043 |    1.00000 |
| binary       | SVM          |        0.99844 |        0.99841 |           0.00168 |  0.00159 |    1.00000 |
| binary       | DecisionTree |        0.99844 |        0.99835 |           0.00175 |  0.00121 |    1.00000 |
| binary       | KNN          |        0.99402 |        0.99366 |           0.00797 |  0.00634 |    1.00000 |
| binary       | Logistic     |        0.98887 |        0.98700 |           0.02487 |  0.01266 |    1.00000 |
| binary       | HDBSCAN      |        0.58503 |        0.68013 |           0.14347 |  0.15323 |    0.57392 |
| binary       | Dummy        |        0.59518 |        0.37118 |           0.04011 |  0.00237 |    1.00000 |
| hierarchical | XGBoost      |        0.95261 |        0.91140 |           0.04625 |  0.08398 |    1.00000 |
| hierarchical | LightGBM     |        0.94617 |        0.90614 |           0.05617 |  0.09011 |    1.00000 |
| hierarchical | RF           |        0.93124 |        0.89428 |           0.06532 |  0.09083 |    1.00000 |
| hierarchical | SVM          |        0.90435 |        0.85202 |           0.05241 |  0.08804 |    1.00000 |
| hierarchical | Logistic     |        0.87585 |        0.83432 |           0.06397 |  0.04459 |    1.00000 |
| hierarchical | KNN          |        0.92234 |        0.82996 |           0.01824 |  0.17004 |    1.00000 |
| hierarchical | DecisionTree |        0.87815 |        0.82978 |           0.07535 |  0.11574 |    1.00000 |
| hierarchical | Dummy        |        0.38937 |        0.07961 |           0.01106 |  0.00113 |    1.00000 |
| multiclass   | LightGBM     |        0.94190 |        0.90370 |           0.06023 |  0.09310 |    1.00000 |
| multiclass   | XGBoost      |        0.94194 |        0.90074 |           0.03618 |  0.09626 |    1.00000 |
| multiclass   | RF           |        0.92974 |        0.89546 |           0.06224 |  0.08797 |    1.00000 |
| multiclass   | Hybrid       |        0.92263 |        0.89021 |           0.05854 |  0.09325 |    1.00000 |
| multiclass   | DecisionTree |        0.87603 |        0.82662 |           0.10257 |  0.11516 |    1.00000 |
| multiclass   | SVM          |        0.86894 |        0.81150 |           0.04436 |  0.10789 |    1.00000 |
| multiclass   | Logistic     |        0.85845 |        0.80958 |           0.06773 |  0.05109 |    1.00000 |
| multiclass   | KNN          |        0.85701 |        0.74481 |           0.05846 |  0.25519 |    1.00000 |
| multiclass   | Dummy        |        0.38937 |        0.07961 |           0.01106 |  0.00113 |    1.00000 |
| multiclass   | HDBSCAN      |        0.01214 |        0.01535 |           0.01988 |  0.13734 |    0.03388 |

F1_gap là Macro F1 train trừ validation. Tại 30 s, LightGBM dẫn đầu cấu hình trực tiếp trả đủ nhãn với Macro F1 0.9037 (SD 0.0602). Phân cấp dẫn đầu là XGBoost với 0.9114. So sánh cửa sổ và độ phủ được thực hiện ở Phase 05.

## Những phiên nào gây ra sai số

Với RF trực tiếp, nhóm G006 chiếm 206/667 lỗi ngoài fold (30.9%). Các phiên sau được xếp theo số cửa sổ sai, nên phiên dài có thể đứng cao hơn. Các lần nhầm giữa LOL và TFT tập trung ở một số lượt thu Global. Phân tích này chỉ dùng development.

| session_id                                      | group   |   cv_fold |   windows |   errors |   accuracy |
|:------------------------------------------------|:--------|----------:|----------:|---------:|-----------:|
| Global/Online Gaming/TFT/TFT1JabriyaAgg.csv     | G006    |         0 |       149 |      103 |     0.3087 |
| Global/Online Gaming/TFT/TFT1SulaibikhatAgg.csv | G006    |         0 |       148 |      101 |     0.3176 |
| Global/Online Gaming/TFT/TFT2CairoAgg.csv       | G007    |         2 |        70 |       67 |     0.0429 |
| Global/Video Streaming/YouTubeOttawaAgg.csv     | G015    |         0 |       101 |       42 |     0.5842 |
| Global/Online Gaming/LOL/LOL2OttawaAgg.csv      | G002    |         1 |       157 |       41 |     0.7389 |
| Local/Video Streaming/YouTube/YouTube29Agg.csv  | G089    |         3 |       118 |       40 |     0.6610 |
| Local/Video Streaming/YouTube/YouTube28Agg.csv  | G088    |         0 |       153 |       35 |     0.7712 |
| Local/Online Gaming/LOL/LOL3Agg.csv             | G028    |         0 |       192 |       14 |     0.9271 |

| actual   | prediction   |   size |
|:---------|:-------------|-------:|
| TFT      | LOL          |    266 |
| LOL      | TFT          |    106 |
| YouTube  | Netflix      |     87 |
| YouTube  | Crave        |     43 |
| Netflix  | YouTube      |     33 |
| TFT      | VAL          |     33 |

## Khi nào cụm có ích

| task         | model   |   unknown |   coverage |   cluster_coverage |   accepted_macro_f1 |
|:-------------|:--------|----------:|-----------:|-------------------:|--------------------:|
| binary       | Hybrid  |         0 |    1.00000 |            0.52305 |             0.99978 |
| binary       | RF      |         0 |    1.00000 |          nan       |             0.99945 |
| binary       | HDBSCAN |      4012 |    0.57392 |            0.57392 |             1.00000 |
| hierarchical | RF      |         0 |    1.00000 |          nan       |             0.89488 |
| multiclass   | RF      |         0 |    1.00000 |          nan       |             0.89365 |
| multiclass   | Hybrid  |         0 |    1.00000 |            0.01126 |             0.88763 |
| multiclass   | HDBSCAN |      9097 |    0.03388 |            0.03388 |             0.09511 |

Coverage tính trên toàn bộ cửa sổ đã được giữ. Cluster coverage là tỷ lệ do luật cụm trả nhãn. F1 có điều kiện dùng các dự đoán được chấp nhận trên tập nhãn cố định. Với bảng dưới, chênh lệch accuracy dùng cùng các cửa sổ và bootstrap 2.000 lần cùng nhóm ở hai phía.

| task       | contrast                     |   windows |   reference_correct |   new_correct |   improved |   lost |   changed |   affected_groups |   accuracy_delta |   delta_low |   delta_high |
|:-----------|:-----------------------------|----------:|--------------------:|--------------:|-----------:|-------:|----------:|------------------:|-----------------:|------------:|-------------:|
| binary     | A30 fallback minus unanimity |      9416 |                8731 |          9404 |        673 |      0 |       682 |                25 |         0.071474 |    0.031736 |     0.120895 |
| binary     | ABCD30 Hybrid minus RF       |      9416 |                9411 |          9414 |          3 |      0 |         3 |                 2 |         0.000319 |    0.000000 |     0.000814 |
| multiclass | ABCD30 Hybrid minus RF       |      9416 |                8749 |          8684 |          0 |     65 |        65 |                 1 |        -0.006903 |   -0.021803 |     0.000000 |

Thí nghiệm phụ cô lập điều kiện RF phải nhất trí tuyệt đối khi thuộc noise. Dùng bản A30 với 30 cây sâu 5, HDBSCAN 100/15 học toàn train từng fold, purity 0,99 và membership 0,70 cố định. Bỏ stump và duyệt validation của bản cũ để chỉ thay chính sách xử lý noise giữa hai biến thể Hybrid. Đây là kiểm tra cơ chế, không phải bản gốc.

| policy           |   windows |   coverage |   unknown |   accuracy |   macro_f1 |   accepted_macro_f1 |
|:-----------------|----------:|-----------:|----------:|-----------:|-----------:|--------------------:|
| RF               |      9416 |    1.00000 |         0 |    0.99873 |    0.99868 |             0.99868 |
| HDBSCAN          |      9416 |    0.25149 |      7048 |    0.25149 |    0.41524 |             1.00000 |
| Hybrid_fallback  |      9416 |    1.00000 |         0 |    0.99873 |    0.99868 |             0.99868 |
| Hybrid_unanimous |      9416 |    0.92757 |       682 |    0.92725 |    0.95084 |             0.99963 |

## Sai số lan truyền

| model        |   windows |   gate_errors |   child_errors_with_right_gate |   wrong_total |   oracle_correct |   gate_cost_accuracy |
|:-------------|----------:|--------------:|-------------------------------:|--------------:|-----------------:|---------------------:|
| DecisionTree |      9416 |            13 |                           1124 |          1137 |             8290 |              0.00117 |
| Dummy        |      9416 |          3791 |                           1905 |          5696 |             5004 |              0.13636 |
| KNN          |      9416 |            62 |                            658 |           720 |             8730 |              0.00361 |
| LightGBM     |      9416 |             3 |                            523 |           526 |             8892 |              0.00021 |
| Logistic     |      9416 |           122 |                           1038 |          1160 |             8376 |              0.01274 |
| RF           |      9416 |             5 |                            646 |           651 |             8770 |              0.00053 |
| SVM          |      9416 |            14 |                            878 |           892 |             8528 |              0.00042 |
| XGBoost      |      9416 |             4 |                            459 |           463 |             8956 |              0.00032 |

Gate_cost_accuracy là accuracy oracle trừ accuracy thực, nhỏ hơn hoặc bằng tỷ lệ lỗi tầng một. Một cửa sổ đã đi sai nhánh thì không thể nhận đúng ứng dụng. Oracle không thay đổi kết quả chính.

[Registry](../results/model_registry.csv) · [Điểm từng fold](../results/cv_fold_metrics.csv) · [Theo lớp](../results/cv_class_metrics.csv) · [Dự đoán ngoài fold](../evaluation/phase04/) · [Định tuyến](../results/hybrid_routing.csv) · [Chi tiết chọn từng fold](../results/phase04/). Thời gian bước này gồm đo đơn lẻ trên train hoặc validation, chưa phải benchmark kiểm soát của Phase 06.


## Tái lập Phase 04



Seed gốc 42. Chạy tuần tự, giới hạn 1 luồng tính toán trên AMD Ryzen 7 5700U with Radeon Graphics (15.34 GiB RAM), Python 3.12.10. Phiên bản đầy đủ trong [reproducibility.json](../results/reproducibility.json) và [tệp khóa](../configs/requirements.lock). Lệnh từ thư mục gốc, dùng môi trường riêng.

~~~powershell
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/search.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/04_collect.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/04_routing_audit.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/04_report.py
~~~
