# Khả năng tổng quát hóa trên phiên khác nhóm

|   features | model    |   train_f1 |   cv_f1 |   f1_sd |    gap |   test_acc |   acc_lo |   acc_hi |   test_f1 |   f1_lo |   f1_hi |   complete_draws |
|-----------:|:---------|-----------:|--------:|--------:|-------:|-----------:|---------:|---------:|----------:|--------:|--------:|-----------------:|
|         19 | CatBoost |     0.9844 |  0.9623 |  0.0073 | 0.0221 |     0.9796 |   0.9697 |   0.9878 |    0.9662 |  0.9447 |  0.9834 |              897 |
|         15 | XGB      |     0.9668 |  0.9344 |  0.0186 | 0.0324 |     0.9515 |   0.9093 |   0.9833 |    0.9339 |  0.8898 |  0.9520 |              897 |

Gap là trung bình Macro F1 train trừ validation của từng fold ngoài. Khoảng 95% theo percentile của 2.000 lần lấy mẫu có hoàn lại 20 nhóm test, giữ nguyên mọi cửa sổ trong nhóm. Accuracy dùng mọi lần lấy mẫu. Macro F1 chỉ dùng lượt đủ cả 7 nhãn, nên là khoảng có điều kiện. Không bao hàm bất định do train lại hay lựa chọn mô hình. Nhóm ít và dữ liệu lịch sử làm giới hạn khả năng suy rộng. Độ lệch giữa các fold, khoảng cách train–validation và độ nhạy ARTT cần được xem cùng nhau. Không thể loại trừ overfitting.

|   features | model    |   candidate |   valid |   coverage |   correct |   accuracy |   correct_yield |
|-----------:|:---------|------------:|--------:|-----------:|----------:|-----------:|----------------:|
|         15 | XGB      |        4848 |    2641 |     0.5448 |      2513 |     0.9515 |          0.5184 |
|         19 | CatBoost |        4848 |    2641 |     0.5448 |      2587 |     0.9796 |          0.5336 |

## Chi tiết test

| model    | application   |   precision |   recall |     f1 |   support |
|:---------|:--------------|------------:|---------:|-------:|----------:|
| CatBoost | Crave         |      1.0000 |   1.0000 | 1.0000 |       226 |
| CatBoost | LOL           |      0.9872 |   0.9746 | 0.9809 |       946 |
| CatBoost | Netflix       |      0.9615 |   0.8333 | 0.8929 |        30 |
| CatBoost | PrimeVideo    |      0.9762 |   0.9762 | 0.9762 |        42 |
| CatBoost | TFT           |      0.9229 |   0.9807 | 0.9509 |       415 |
| CatBoost | VAL           |      1.0000 |   0.9381 | 0.9681 |       210 |
| CatBoost | YouTube       |      0.9923 |   0.9961 | 0.9942 |       772 |
| XGB      | Crave         |      0.7764 |   0.8142 | 0.7948 |       226 |
| XGB      | LOL           |      0.9947 |   0.9894 | 0.9921 |       946 |
| XGB      | Netflix       |      0.8750 |   0.9333 | 0.9032 |        30 |
| XGB      | PrimeVideo    |      0.9535 |   0.9762 | 0.9647 |        42 |
| XGB      | TFT           |      0.9645 |   0.9807 | 0.9725 |       415 |
| XGB      | VAL           |      0.9809 |   0.9762 | 0.9785 |       210 |
| XGB      | YouTube       |      0.9406 |   0.9223 | 0.9313 |       772 |

[Chi tiết CV](cross_validation_results.csv) · [Từng lớp](per_class_metrics.csv) · [Bootstrap và refit](model_comparison.csv). Mỗi tệp confusion_N_model.csv có hàng là nhãn thật, cột là dự đoán. Đường học dùng RF cố định, lấy khoảng 40%, 70% và 100% nhóm theo lớp trong train, chấm trên cùng validation. Một lượt con mỗi mức và fold nên đường có thể không đơn điệu.

![train_validation](figures/train_validation.png)
![gap](figures/gap.png)
![learning_curve](figures/learning_curve.png)
![confusion_matrix](figures/confusion_matrix.png)
![per_class_f1](figures/per_class_f1.png)
