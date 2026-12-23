# Đối chứng ở cửa sổ 30 s

Điểm 0–1. Mỗi fold cùng trọng số. Thứ tự theo validation, không xếp theo test. Với HDBSCAN đứng riêng, từ chối bị tính là bỏ sót. [Kết quả](model_comparison.csv) gồm cả tỷ lệ nhận dự đoán, train sau refit và khoảng tin cậy.

## Offline, 19 biến

| model    |   train_accuracy |   train_f1 |   cv_accuracy |   accuracy_sd |   cv_f1 |   f1_sd |    gap |   test_acc |   test_f1 | selected   |
|:---------|-----------------:|-----------:|--------------:|--------------:|--------:|--------:|-------:|-----------:|----------:|:-----------|
| CatBoost |           0.9916 |     0.9844 |        0.9778 |        0.0111 |  0.9623 |  0.0073 | 0.0221 |     0.9796 |    0.9662 | True       |
| RF       |           0.9925 |     0.9921 |        0.9770 |        0.0122 |  0.9517 |  0.0417 | 0.0403 |     0.9799 |    0.9653 | False      |
| H+RF     |           0.9910 |     0.9905 |        0.9768 |        0.0125 |  0.9516 |  0.0416 | 0.0389 |     0.9799 |    0.9653 | False      |
| H+LGBM   |           0.9976 |     0.9976 |        0.9484 |        0.0481 |  0.9456 |  0.0353 | 0.0520 |     0.9826 |    0.9656 | False      |
| LGBM     |           0.9996 |     0.9997 |        0.9446 |        0.0592 |  0.9446 |  0.0385 | 0.0551 |     0.9826 |    0.9656 | False      |
| XGB      |           0.9999 |     0.9999 |        0.9436 |        0.0389 |  0.9307 |  0.0427 | 0.0692 |     0.9867 |    0.9744 | False      |
| HistGB   |           1.0000 |     1.0000 |        0.9374 |        0.0568 |  0.9232 |  0.0630 | 0.0768 |     0.9894 |    0.9835 | False      |
| HDBSCAN  |           0.2821 |     0.3726 |        0.1687 |        0.0915 |  0.2660 |  0.0979 | 0.1066 |     0.1624 |    0.2985 | False      |

## Không ARTT, 15 biến

| model    |   train_accuracy |   train_f1 |   cv_accuracy |   accuracy_sd |   cv_f1 |   f1_sd |    gap |   test_acc |   test_f1 | selected   |
|:---------|-----------------:|-----------:|--------------:|--------------:|--------:|--------:|-------:|-----------:|----------:|:-----------|
| XGB      |           0.9685 |     0.9668 |        0.9511 |        0.0100 |  0.9344 |  0.0186 | 0.0324 |     0.9515 |    0.9339 | True       |
| LGBM     |           0.9730 |     0.9742 |        0.9468 |        0.0165 |  0.9318 |  0.0237 | 0.0423 |     0.9421 |    0.9238 | False      |
| HistGB   |           0.9774 |     0.9766 |        0.9477 |        0.0114 |  0.9304 |  0.0179 | 0.0462 |     0.9496 |    0.9347 | False      |
| H+LGBM   |           0.9694 |     0.9709 |        0.9447 |        0.0178 |  0.9300 |  0.0239 | 0.0409 |     0.9421 |    0.9238 | False      |
| RF       |           0.9713 |     0.9683 |        0.9432 |        0.0113 |  0.9294 |  0.0143 | 0.0390 |     0.9489 |    0.9254 | False      |
| H+RF     |           0.9680 |     0.9653 |        0.9428 |        0.0121 |  0.9288 |  0.0145 | 0.0365 |     0.9489 |    0.9254 | False      |
| CatBoost |           0.9522 |     0.9422 |        0.9359 |        0.0121 |  0.9176 |  0.0197 | 0.0246 |     0.9337 |    0.9065 | False      |
| HDBSCAN  |           0.3503 |     0.4331 |        0.2772 |        0.1419 |  0.3791 |  0.0605 | 0.0540 |     0.3525 |    0.4142 | False      |

## Chuỗi 30 × 7 có ARTT, 2 epoch CPU

| model            |   cv_acc |   cv_f1 |     sd |    gap |   accuracy |     f1 |
|:-----------------|---------:|--------:|-------:|-------:|-----------:|-------:|
| BiLSTM-Attention |   0.5539 |  0.5775 | 0.0633 | 0.0383 |     0.7221 | 0.6458 |
| CNN              |   0.8588 |  0.8278 | 0.0822 | 0.0683 |     0.8588 | 0.8444 |
| Transformer      |   0.7536 |  0.7062 | 0.0752 | 0.0971 |     0.8095 | 0.7610 |

Hai cột cuối là test. Đây là lần train mới theo cùng nhóm, với biểu diễn và ngân sách riêng. Không tái lập số công bố GPU của notebook.

## Ba nhóm QoS

|   features |   accuracy |     f1 |
|-----------:|-----------:|-------:|
|    15.0000 |     0.9442 | 0.9006 |
|    19.0000 |     0.9909 | 0.9848 |

RF cố định, 5 fold development. Dùng ánh xạ ứng dụng sang eSports_Gaming, LowRTT_OTT và HighRTT_Streaming trong script nguồn. Đây là nhãn quy ước theo ứng dụng, không phải phép đo QoS độc lập.

![accuracy](figures/accuracy.png)
![macro_f1](figures/macro_f1.png)
