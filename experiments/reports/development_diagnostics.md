# Phase 05 · Kiểm tra khả năng khái quát trên development

Đã kiểm tra 226 cấu hình cố định × 4 fold. 210 cấu hình chính gồm 200 phép so chéo hai tác vụ trực tiếp, năm độ dài, năm bộ biến và bốn thuật toán, cùng mười cấu hình phân cấp. 16 cấu hình chỉ để kiểm tra độ nhạy. Cùng 86 phiên, 76 nhóm cho mọi độ dài. Chưa mở dự đoán test khi lập báo cáo này.

## Đặc trưng thay đổi điểm như thế nào

A gồm năm biến cũ. AB thêm phân vị và phân tán băng thông. C dùng sáu thống kê RTT và số giây có RTT. C_signal bỏ biến đếm. ABC nối băng thông và RTT. D bổ sung đặc trưng động học và khoảng trống. ABD loại toàn bộ RTT. [Định nghĩa từng biến](feature_spec.md).

**Macro F1 nhị phân** · Trung bình không trọng số qua bốn fold ở 30 giây.

| bundle   |      RF |   Hybrid |   XGBoost |   LightGBM |
|:---------|--------:|---------:|----------:|-----------:|
| A        | 0.99896 |  0.99896 |   0.99929 |    0.99929 |
| AB       | 0.99921 |  0.99921 |   0.99918 |    0.99918 |
| C_signal | 0.91148 |  0.91148 |   0.89845 |    0.89779 |
| C        | 0.95141 |  0.95119 |   0.97660 |    0.95111 |
| ABC      | 0.99911 |  0.99918 |   0.99943 |    0.99910 |
| ABD      | 0.99943 |  0.99900 |   0.99954 |    0.99954 |
| ABCD     | 0.99943 |  0.99953 |   0.99954 |    0.99969 |

**Macro F1 bảy ứng dụng** · Dự đoán trực tiếp ở 30 giây.

| bundle   |      RF |   Hybrid |   XGBoost |   LightGBM |
|:---------|--------:|---------:|----------:|-----------:|
| A        | 0.82098 |  0.82098 |   0.78676 |    0.79363 |
| AB       | 0.84952 |  0.84944 |   0.82902 |    0.84140 |
| C_signal | 0.52803 |  0.52803 |   0.52082 |    0.51497 |
| C        | 0.54300 |  0.54306 |   0.56091 |    0.54729 |
| ABC      | 0.87852 |  0.87852 |   0.89714 |    0.88907 |
| ABD      | 0.89157 |  0.89196 |   0.87693 |    0.87868 |
| ABCD     | 0.90877 |  0.89786 |   0.90160 |    0.90643 |

RF có 60 cây, độ sâu tối đa 12 và ít nhất 3 mẫu mỗi lá. Hybrid dùng cùng RF, purity tối thiểu 0,98 và membership tối thiểu 0,75. HDBSCAN học tối đa 6.000 cửa sổ trong train. Dùng chung hình học không nhãn và tọa độ chiếu trong một fold cho hai tác vụ. Quy tắc cụm chỉ nhìn nhãn train của từng tác vụ. XGBoost và LightGBM có 80 vòng cố định, không early stopping trên fold đánh giá. [Cấu hình đầy đủ](../configs/ablation_plan.json) · [Chi tiết từng fold](../results/ablation_folds.csv) · [Toàn bộ ablation](../results/feature_ablation.csv).

### Thay đổi khi thêm đặc trưng vào RF 7 lớp

Mỗi dòng so phương án sau trừ phương án trước trên đúng 9.416 dự đoán ngoài fold. Improved và lost chỉ đếm thay đổi đúng/sai. Groups_changed đếm nhóm có ít nhất một dự đoán thay đổi. Khoảng phân vị 95% ghép cặp trên 2.000 lần lấy lại nhóm, lấy Macro F1 gộp trên các lần đủ lớp. Không hiệu chỉnh nhiều phép so. Khi khoảng phủ 0, không thể kết luận lợi ích nhất quán. [Mọi cặp](../results/paired_ablation_effects.csv).

| baseline   | alternative   |   improved |   lost |   groups_changed |   delta_macro_f1 |   macro_delta_low |   macro_delta_high |
|:-----------|:--------------|-----------:|-------:|-----------------:|-----------------:|------------------:|-------------------:|
| A          | AB            |        386 |    135 |               66 |          0.02458 |           0.01524 |            0.04115 |
| AB         | ABC           |        577 |    474 |               70 |          0.03221 |          -0.02879 |            0.08526 |
| ABC        | ABCD          |        335 |     55 |               42 |          0.03597 |           0.00679 |            0.07251 |
| A          | ABCD          |        853 |    219 |               71 |          0.09276 |           0.05419 |            0.13821 |
| C          | ABC           |       3005 |    113 |               71 |          0.34965 |           0.28657 |            0.41313 |
| C_signal   | C             |        302 |    134 |               47 |          0.01327 |          -0.00331 |            0.04198 |
| ABD        | ABCD          |        331 |    239 |               60 |          0.02597 |          -0.01944 |            0.07053 |

## Độ dài cửa sổ và mẫu thực sự được chấm

Các cấu hình dẫn đầu của lưới cố định cho từng độ dài. Đây là kết quả mô tả, có thiên lệch khi chọn số cao nhất trong nhiều phép thử. Chọn chính thức còn xét các mô hình nested CV, chi phí và độ dài quan sát.

| task         |   width_s | model    | bundle   |   val_macro_f1 |   val_macro_f1_sd |   train_macro_f1 |   f1_gap |
|:-------------|----------:|:---------|:---------|---------------:|------------------:|-----------------:|---------:|
| binary       |         5 | XGBoost  | ABCD     |        0.98528 |           0.02288 |          0.99945 |  0.01417 |
| binary       |        10 | XGBoost  | ABC      |        0.99538 |           0.00673 |          0.99963 |  0.00425 |
| binary       |        15 | XGBoost  | ABCD     |        0.99438 |           0.00837 |          0.99980 |  0.00543 |
| binary       |        30 | LightGBM | ABCD     |        0.99969 |           0.00039 |          0.99996 |  0.00027 |
| binary       |        60 | LightGBM | A        |        0.99980 |           0.00040 |          0.99978 | -0.00002 |
| hierarchical |         5 | LightGBM | ABCD     |        0.70526 |           0.07095 |          0.95034 |  0.24508 |
| hierarchical |        10 | XGBoost  | ABCD     |        0.76486 |           0.07182 |          0.95977 |  0.19491 |
| hierarchical |        15 | XGBoost  | ABCD     |        0.81484 |           0.05960 |          0.97293 |  0.15809 |
| hierarchical |        30 | XGBoost  | ABCD     |        0.90928 |           0.04522 |          0.99327 |  0.08398 |
| hierarchical |        60 | LightGBM | ABCD     |        0.91025 |           0.03291 |          0.99987 |  0.08962 |
| multiclass   |         5 | LightGBM | AB       |        0.72597 |           0.02058 |          0.77918 |  0.05321 |
| multiclass   |        10 | LightGBM | AB       |        0.78984 |           0.02420 |          0.88103 |  0.09119 |
| multiclass   |        15 | RF       | ABCD     |        0.82463 |           0.06243 |          0.96637 |  0.14175 |
| multiclass   |        30 | RF       | ABCD     |        0.90877 |           0.03627 |          0.98945 |  0.08069 |
| multiclass   |        60 | Hybrid   | ABCD     |        0.92668 |           0.03501 |          0.99797 |  0.07129 |

RF với ABCD, phân loại trực tiếp. Macro F1 theo giây chung dùng trọng số là số giây ghi nhận trong cửa sổ mà cả năm cách chia đều giữ. Giao này có 165,055 giây thuộc 86 phiên. Mỗi cách chia nhận cùng trọng số cho từng giây chung dù có thể sử dụng ngữ cảnh dài ngắn khác nhau. Cột session_weighted_macro_f1 cho mỗi phiên tổng trọng số 1. Cột cuối là độ phủ thấp nhất trong bảy ứng dụng. [Cửa sổ](../results/window_size_comparison.csv) · [Giao theo lớp](../results/common_signal_support.csv).

|   width_s |     windows |   val_macro_f1 |   val_macro_f1_sd |   pooled_oof_macro_f1 |   session_weighted_macro_f1 |   common_seconds_macro_f1 |   window_coverage |   least_class_window_coverage |
|----------:|------------:|---------------:|------------------:|----------------------:|----------------------------:|--------------------------:|------------------:|------------------------------:|
|   5.00000 | 56601.00000 |        0.71204 |           0.07983 |               0.70227 |                     0.72149 |                   0.65808 |           0.57410 |                       0.17781 |
|  10.00000 | 25950.00000 |        0.77661 |           0.07926 |               0.77133 |                     0.78018 |                   0.72206 |           0.52599 |                       0.17287 |
|  15.00000 | 19808.00000 |        0.82463 |           0.06243 |               0.82785 |                     0.84131 |                   0.77868 |           0.60159 |                       0.19383 |
|  30.00000 |  9416.00000 |        0.90877 |           0.03627 |               0.91139 |                     0.91866 |                   0.88237 |           0.57060 |                       0.08971 |
|  60.00000 |  4525.00000 |        0.92668 |           0.03501 |               0.91648 |                     0.95313 |                   0.91867 |           0.54544 |                       0.02735 |

### Độ nhạy với bản ghi thưa

ABCD, RF, 30 giây. Primary giữ tối thiểu 10 giây, any_observed giữ ít nhất 1 giây và below_cutoff chỉ chấm đoạn có 1–9 giây. Hàng fit primary và score below_cutoff là kiểm tra ngoại suy. Giây thiếu vẫn giữ NaN. Không gán nhãn quan sát cho cửa sổ hoàn toàn rỗng. Coverage là số cửa sổ được chấm chia toàn bộ ứng viên gồm cả khoảng trống. Fraction_candidates_correct là phần ứng viên nhận được dự đoán đúng. Mẫu số này khác accuracy có điều kiện trên cửa sổ được chấm.

| task       | fit_rule     | score_rule   |   windows |   coverage |   accuracy |   macro_f1_present |   fraction_candidates_correct |
|:-----------|:-------------|:-------------|----------:|-----------:|-----------:|-------------------:|------------------------------:|
| binary     | primary      | primary      |      9416 |    0.57060 |    0.99947 |            0.99945 |                       0.57029 |
| binary     | primary      | below_cutoff |      6451 |    0.39092 |    0.94807 |            0.60501 |                       0.37062 |
| binary     | primary      | any_observed |     15867 |    0.96152 |    0.97857 |            0.97165 |                       0.94092 |
| binary     | any_observed | primary      |      9416 |    0.57060 |    0.99979 |            0.99978 |                       0.57048 |
| binary     | any_observed | below_cutoff |      6451 |    0.39092 |    0.99814 |            0.94293 |                       0.39020 |
| binary     | any_observed | any_observed |     15867 |    0.96152 |    0.99912 |            0.99880 |                       0.96067 |
| multiclass | primary      | primary      |      9416 |    0.57060 |    0.95178 |            0.91139 |                       0.54309 |
| multiclass | primary      | below_cutoff |      6451 |    0.39092 |    0.74500 |            0.47510 |                       0.29124 |
| multiclass | primary      | any_observed |     15867 |    0.96152 |    0.86771 |            0.82416 |                       0.83432 |
| multiclass | any_observed | primary      |      9416 |    0.57060 |    0.91971 |            0.87647 |                       0.52478 |
| multiclass | any_observed | below_cutoff |      6451 |    0.39092 |    0.86452 |            0.72694 |                       0.33796 |
| multiclass | any_observed | any_observed |     15867 |    0.96152 |    0.89727 |            0.88845 |                       0.86274 |

[Độ nhạy 5, 30 và 60 giây](../results/coverage_sensitivity.csv) · [Từng ứng dụng](../results/coverage_sensitivity_by_app.csv). Độ phủ Netflix thấp làm thay đổi trọng số của lớp này trong accuracy. Điểm khi loại đoạn thưa không đại diện toàn bộ thời gian chạy ứng dụng.

## Overfitting và đối chứng âm

Trung bình Macro F1 trên bốn fold ở 30 giây với RF. Cột random_window_unsafe cố tình đưa cửa sổ cùng file vào cả hai phía, chỉ làm đối chứng. By_file_only tách file nhưng vẫn có thể tách nhóm thu liên quan. Phương án chính là grouped. Các cách chia cũng thay đổi thành phần fold nên chênh lệch không phải ước lượng nhân quả của leakage.

| task       | bundle   |   by_file_only |   grouped |   random_window_unsafe |
|:-----------|:---------|---------------:|----------:|-----------------------:|
| binary     | A        |        0.99910 |   0.99896 |                0.99934 |
| binary     | ABCD     |        0.99947 |   0.99943 |                0.99945 |
| multiclass | A        |        0.79642 |   0.82098 |                0.84629 |
| multiclass | ABCD     |        0.87408 |   0.90877 |                0.96048 |

[Chi tiết độ giao nhóm](../results/split_sensitivity.csv) · [Train và validation của 254 cấu hình](../results/overfitting_analysis.csv).

### Xáo nhãn

Hoán đổi vector nhãn nguyên nhóm giữa các nhóm có cùng số phiên, không đổi cửa sổ trong phiên. RF ABCD, 30 giây, 20 lần, báo Macro F1 gộp ngoài fold. Đối chứng bổ sung cho [50 lần xáo ở Phase 02](../results/session_shuffle.csv). Các nhóm lớn ít hoán đổi được, các lần xáo có phụ thuộc, không chuyển kết quả thành p-value.

| task       |   draws |    mean |      sd |   maximum |   min_train_classes |
|:-----------|--------:|--------:|--------:|----------:|--------------------:|
| binary     |      20 | 0.54611 | 0.08484 |   0.71367 |                   2 |
| multiclass |      20 | 0.12032 | 0.05431 |   0.28485 |                   7 |

### Học theo số phiên và độ phức tạp

Giữ nguyên validation, lấy 25%, 50%, 75% và 100% số nhóm train. Chọn trước ít nhất một nhóm mỗi lớp, sau đó thêm các nhóm theo hai thứ tự ngẫu nhiên lồng nhau. Số phiên trung bình có phần thập phân. Độ lệch chuẩn giữa bốn fold sau khi lấy trung bình hai thứ tự. Hai đầu đường học cho biết độ nhạy với số phiên. Ở 100% hai thứ tự cho cùng tập huấn luyện.

| task         | model    |   train_sessions_mean |   train_macro_f1_mean |   val_macro_f1_mean |   val_macro_f1_std |   val_accuracy_mean |   f1_gap_mean |
|:-------------|:---------|----------------------:|----------------------:|--------------------:|-------------------:|--------------------:|--------------:|
| binary       | RF       |              16.25000 |               0.99974 |             0.98976 |            0.01849 |             0.98985 |       0.00998 |
| multiclass   | RF       |              16.25000 |               0.99426 |             0.69610 |            0.08523 |             0.74781 |       0.29816 |
| multiclass   | XGBoost  |              16.25000 |               0.99529 |             0.69216 |            0.06804 |             0.74259 |       0.30313 |
| multiclass   | LightGBM |              16.25000 |               1.00000 |             0.67741 |            0.09824 |             0.73191 |       0.32259 |
| hierarchical | XGBoost  |              16.25000 |               0.99479 |             0.69867 |            0.03515 |             0.75068 |       0.29612 |
| binary       | RF       |              64.50000 |               0.99978 |             0.99943 |            0.00017 |             0.99947 |       0.00035 |
| multiclass   | RF       |              64.50000 |               0.98945 |             0.90877 |            0.03627 |             0.95132 |       0.08069 |
| multiclass   | XGBoost  |              64.50000 |               0.99017 |             0.90160 |            0.03059 |             0.94131 |       0.08857 |
| multiclass   | LightGBM |              64.50000 |               0.99961 |             0.90643 |            0.05704 |             0.94681 |       0.09319 |
| hierarchical | XGBoost  |              64.50000 |               0.99327 |             0.90928 |            0.04522 |             0.95080 |       0.08398 |

Đường validation theo độ sâu RF, giữ min_samples_leaf bằng 3, nhãn ∞ là không giới hạn độ sâu. Thí nghiệm riêng cho số mẫu tối thiểu mỗi lá được giữ ở độ sâu 12.

| setting   |   train_macro_f1_mean |   val_macro_f1_mean |   val_macro_f1_std |   f1_gap_mean |
|:----------|----------------------:|--------------------:|-------------------:|--------------:|
| 2.0       |               0.65176 |             0.63323 |            0.06821 |       0.01853 |
| 4.0       |               0.88736 |             0.84409 |            0.02870 |       0.04327 |
| 6.0       |               0.95609 |             0.89426 |            0.05867 |       0.06183 |
| 8.0       |               0.97714 |             0.90519 |            0.04710 |       0.07195 |
| 12.0      |               0.98945 |             0.90877 |            0.03627 |       0.08069 |
| 18.0      |               0.99298 |             0.90285 |            0.04731 |       0.09014 |
| ∞         |               0.99305 |             0.90214 |            0.04744 |       0.09091 |

[Learning curves](../results/learning_curves_summary.csv) · [Validation curves](../results/validation_curves_summary.csv). Gap nhỏ cần được đọc cùng độ phủ lớp và kiểm tra môi trường. Các mô hình có gap lớn có nguy cơ học đặc thù phiên.

### Thay đổi phân hoạch nhóm

Năm lần chia bốn fold khác nhau, lấy năm seed đầu từ 5042 cho đủ bảy lớp trong mọi fold, không theo điểm. Báo trung bình, độ lệch chuẩn và biên của năm trung bình theo fold. Cùng tập development được tái sử dụng nên đây là phân tích độ nhạy, không phải năm lần kiểm chứng độc lập.

| task         | model   | bundle   |    mean |      sd |     low |    high |
|:-------------|:--------|:---------|--------:|--------:|--------:|--------:|
| binary       | RF      | A        | 0.99885 | 0.00035 | 0.99832 | 0.99916 |
| binary       | RF      | ABCD     | 0.99945 | 0.00006 | 0.99938 | 0.99953 |
| hierarchical | XGBoost | ABCD     | 0.89330 | 0.01337 | 0.87186 | 0.90662 |
| multiclass   | RF      | A        | 0.80474 | 0.00875 | 0.79563 | 0.81549 |
| multiclass   | RF      | ABCD     | 0.90163 | 0.01784 | 0.87126 | 0.91477 |
| multiclass   | XGBoost | ABCD     | 0.88540 | 0.01888 | 0.85601 | 0.90466 |

[Seed và nhóm](../results/repeated_group_splits.csv) · [Điểm từng lần](../results/repeated_group_results.csv).

### Loại cả hai phía của các cặp có tín hiệu chồng lấn

Trong development có 7 file Crave còn lại của các cặp đã phát hiện ở Phase 02. Tất cả file YouTube bao trùm đã bị loại từ đầu. Hai cột chấm trên cùng 79 phiên của sáu ứng dụng khác. Cột đầu giữ Crave trong train, cột sau loại hoàn toàn. Dự đoán Crave ở cột đầu là lỗi. Macro F1 dùng sáu nhãn đích hoặc hai nhãn nhị phân. Không có bằng chứng độc lập để xác nhận nhãn của các đoạn trùng. [Kết quả](../results/conflict_sensitivity.csv).

| task       | model   | bundle   |   Crave_in_train |   Crave_removed |
|:-----------|:--------|:---------|-----------------:|----------------:|
| binary     | RF      | A        |          0.99894 |         0.99870 |
| binary     | RF      | ABCD     |          0.99941 |         0.99941 |
| binary     | XGBoost | A        |          0.99929 |         0.99870 |
| binary     | XGBoost | ABCD     |          0.99953 |         0.99965 |
| multiclass | RF      | A        |          0.81988 |         0.82185 |
| multiclass | RF      | ABCD     |          0.90059 |         0.89862 |
| multiclass | XGBoost | A        |          0.78787 |         0.78999 |
| multiclass | XGBoost | ABCD     |          0.89019 |         0.88578 |

## Miền truy cập và thời điểm chưa thấy

Trong 400 tổ hợp miền × mô hình × tác vụ có 208 phép đo được và 192 trường hợp thiếu ít nhất hai lớp chung. Phép thử gỡ mọi nhóm liên quan ở phía train, sau đó chỉ học và chấm các ứng dụng có ở cả hai miền. Giữ lại cả trường hợp không khả thi trong [bảng đầy đủ](../results/generalization_results.csv). Phân biệt Local và Global chỉ kiểm tra được LOL, TFT, VAL, YouTube.

| model           |   Global |   Local |
|:----------------|---------:|--------:|
| Hybrid_ABCD30   |  0.94339 | 0.96149 |
| LightGBM_ABCD30 |  0.56469 | 0.95892 |
| RF_A30          |  0.94610 | 0.92830 |
| RF_ABCD30       |  0.94339 | 0.96149 |
| RF_ABD30        |  0.96419 | 0.96610 |
| RF_C_signal30   |  0.26982 | 0.40054 |
| XGBoost_ABCD30  |  0.60921 | 0.95639 |
| legacy_RF_A30   |  0.93093 | 0.92085 |

Trong 11 tổ hợp quốc gia, nhà mạng và kết nối, chỉ 3 có cả game và video. Tách đồng thời 18 phiên thuộc các tổ hợp này, gỡ nhóm liên quan rồi huấn luyện trên phần còn lại. Thử thứ hai dùng nhóm kết thúc trước 01/08/2024 để dự đoán nhóm bắt đầu từ mốc đó. Giờ nguồn có thể khác múi giờ. Không có mốc thời gian toàn cục cho đủ bảy ứng dụng ở cả hai phía, vì PrimeVideo kết thúc trước khi Crave bắt đầu. [Hỗ trợ theo thời gian](../results/chronology_support.csv) · [Theo môi trường](../results/joint_environment_support.csv).

Bảng sau dùng RF học toàn bộ lớp có ở train. Macro F1 chỉ lấy trung bình trên nhãn thật xuất hiện ở phía đánh giá, dự đoán ngoài tập đó vẫn tính sai. [Cả phương án giới hạn lớp chung](../results/context_time_challenges.csv).

| challenge                      | task       | bundle   |   eval_sessions |   eval_groups |   accuracy |   macro_f1_present |   mean_session_accuracy |   out_of_eval_labels |
|:-------------------------------|:-----------|:---------|----------------:|--------------:|-----------:|-------------------:|------------------------:|---------------------:|
| unseen_joint_context           | binary     | A        |              18 |            14 |    0.99951 |            0.99944 |                 0.99948 |                    0 |
| unseen_joint_context           | binary     | C_signal |              18 |            14 |    0.32216 |            0.24366 |                 0.27778 |                    0 |
| unseen_joint_context           | binary     | ABD      |              18 |            14 |    0.99951 |            0.99944 |                 0.99948 |                    0 |
| unseen_joint_context           | binary     | ABCD     |              18 |            14 |    0.99951 |            0.99944 |                 0.99921 |                    0 |
| unseen_joint_context           | multiclass | A        |              18 |            14 |    0.91545 |            0.93754 |                 0.91689 |                   91 |
| unseen_joint_context           | multiclass | C_signal |              18 |            14 |    0.31535 |            0.13538 |                 0.22222 |                  324 |
| unseen_joint_context           | multiclass | ABD      |              18 |            14 |    0.96307 |            0.96134 |                 0.95774 |                    6 |
| unseen_joint_context           | multiclass | ABCD     |              18 |            14 |    0.96307 |            0.95787 |                 0.95916 |                    0 |
| before_August_vs_August_onward | binary     | A        |              24 |            16 |    0.99889 |            0.99889 |                 0.99920 |                    0 |
| before_August_vs_August_onward | binary     | C_signal |              24 |            16 |    0.66085 |            0.59695 |                 0.49968 |                    0 |
| before_August_vs_August_onward | binary     | ABD      |              24 |            16 |    0.99889 |            0.99889 |                 0.99920 |                    0 |
| before_August_vs_August_onward | binary     | ABCD     |              24 |            16 |    0.99889 |            0.99889 |                 0.99920 |                    0 |
| before_August_vs_August_onward | multiclass | A        |              24 |            16 |    0.90053 |            0.93013 |                 0.90479 |                  234 |
| before_August_vs_August_onward | multiclass | C_signal |              24 |            16 |    0.49210 |            0.25447 |                 0.26698 |                  540 |
| before_August_vs_August_onward | multiclass | ABD      |              24 |            16 |    0.96010 |            0.96065 |                 0.95868 |                   62 |
| before_August_vs_August_onward | multiclass | ABCD     |              24 |            16 |    0.73150 |            0.81970 |                 0.80504 |                  698 |

Kiểm tra nội bộ cùng quốc gia, operator, kết nối và category. Chỉ dùng môi trường một category có ít nhất hai ứng dụng và tám nhóm. Huấn luyện và chấm ngoài fold trong từng môi trường. Tách riêng độ khó phân biệt ứng dụng sau khi loại bỏ ranh giới game–video.

| operator   | connection   | category   |   n_classes | model   | bundle   |   sessions |   accuracy |   macro_f1 |
|:-----------|:-------------|:-----------|------------:|:--------|:---------|-----------:|-----------:|-----------:|
| Rogers     | 5G           | Streaming  |           4 | RF      | A        |         42 |    0.81929 |    0.72516 |
| Rogers     | 5G           | Streaming  |           4 | RF      | C_signal |         42 |    0.79640 |    0.72559 |
| Rogers     | 5G           | Streaming  |           4 | RF      | ABD      |         42 |    0.88919 |    0.79477 |
| Rogers     | 5G           | Streaming  |           4 | RF      | ABCD     |         42 |    0.90812 |    0.84458 |
| Rogers     | 5G           | Streaming  |           4 | XGBoost | ABCD     |         42 |    0.90171 |    0.83576 |
| Rogers     | 5GHotspot    | Gaming     |           3 | RF      | A        |         20 |    0.91945 |    0.92151 |
| Rogers     | 5GHotspot    | Gaming     |           3 | RF      | C_signal |         20 |    0.41277 |    0.31759 |
| Rogers     | 5GHotspot    | Gaming     |           3 | RF      | ABD      |         20 |    0.94199 |    0.94646 |
| Rogers     | 5GHotspot    | Gaming     |           3 | RF      | ABCD     |         20 |    0.90860 |    0.91964 |
| Rogers     | 5GHotspot    | Gaming     |           3 | XGBoost | ABCD     |         20 |    0.89816 |    0.90699 |

Các lớp streaming chuyên biệt tập trung ở Rogers 5G Canada, game tại cùng nhà mạng chủ yếu dùng 5GHotspot. Không dùng nhãn môi trường làm đầu vào mô hình. Tuy vậy, RTT, băng thông và mật độ bản ghi có thể mang thông tin gián tiếp. Chưa đủ cơ sở suy rộng cho người dùng, thiết bị, nhà mạng hoặc ứng dụng mới. [Đối chứng trong miền](../results/within_context_results.csv).


## Tái lập Phase 05 · development



Seed gốc 42. Chạy tuần tự, giới hạn 1 luồng tính toán trên AMD Ryzen 7 5700U with Radeon Graphics (15.34 GiB RAM), Python 3.12.10. Phiên bản đầy đủ trong [reproducibility.json](../results/reproducibility.json) và [tệp khóa](../configs/requirements.lock). Lệnh từ thư mục gốc, dùng môi trường riêng.

~~~powershell
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/ablate.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_collect.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_diagnostics.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_coverage.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_robustness.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/05_dev_report.py
~~~
