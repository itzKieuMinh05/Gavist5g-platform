# Định tuyến và từ chối Unknown

## Test có 7 nhãn đã biết

|   features | model   |   windows |   early |   changed |   fixed |   harmed |   unknown_rate |   delta_accuracy |   delta_f1 |   overhead_ms |
|-----------:|:--------|----------:|--------:|----------:|--------:|---------:|---------------:|-----------------:|-----------:|--------------:|
|         19 | H+RF    |      2641 |  0.1628 |         0 |       0 |        0 |         0.0988 |           0.0000 |     0.0000 |        0.0416 |
|         19 | H+LGBM  |      2641 |  0.1628 |         0 |       0 |        0 |         0.0375 |           0.0000 |     0.0000 |        0.0358 |
|         15 | H+RF    |      2641 |  0.3529 |         0 |       0 |        0 |         0.0795 |           0.0000 |     0.0000 |        0.0424 |
|         15 | H+LGBM  |      2641 |  0.3529 |         0 |       0 |        0 |         0.0379 |           0.0000 |     0.0000 |        0.0324 |

Early là tỷ lệ kết thúc tại cụm. Changed đếm khác biệt so với classifier thuần trên cùng hàng. Fixed và harmed đếm sửa đúng và đổi đúng thành sai. Delta là Hybrid trừ classifier thuần. Unknown_rate là tỷ lệ sẽ bị từ chối nếu bật luật ngoài cụm và xác suất tối đa dưới 0,85. Điểm closed-set dùng dự đoán trước khi từ chối. Overhead tính theo ms/cửa sổ cho một lượt batch, xem thêm [benchmark](COMPUTATIONAL_BENCHMARK.md).

|   features |   accepted |   test_acc |   test_f1 |
|-----------:|-----------:|-----------:|----------:|
|    19.0000 |     0.1628 |     0.1624 |    0.2985 |
|    15.0000 |     0.3529 |     0.3525 |    0.4142 |

Accepted của HDBSCAN độc lập dùng mẫu số cửa sổ hợp lệ. Không có classifier dự phòng. [Theo fold](hybrid_routing_metrics.csv).

## Giữ lại từng ứng dụng làm Unknown

| model   | unseen     |   recall |     f1 |   false_reject |   known_accuracy |
|:--------|:-----------|---------:|-------:|---------------:|-----------------:|
| H+RF    | Crave      |   0.9257 | 0.4425 |         0.1887 |           0.8040 |
| H+RF    | LOL        |   0.3626 | 0.3310 |         0.1450 |           0.8512 |
| H+RF    | Netflix    |   0.1400 | 0.0252 |         0.1450 |           0.8475 |
| H+RF    | PrimeVideo |   0.2236 | 0.1654 |         0.1475 |           0.8455 |
| H+RF    | TFT        |   0.2500 | 0.2157 |         0.1743 |           0.8232 |
| H+RF    | VAL        |   0.8902 | 0.4396 |         0.1703 |           0.8238 |
| RF      | Crave      |   0.9393 | 0.4050 |         0.2256 |           0.7723 |
| RF      | LOL        |   0.5886 | 0.4227 |         0.2093 |           0.7894 |
| RF      | Netflix    |   0.1400 | 0.0196 |         0.1909 |           0.8066 |
| RF      | PrimeVideo |   0.2236 | 0.1393 |         0.1980 |           0.7999 |
| RF      | TFT        |   0.4005 | 0.3066 |         0.1979 |           0.8017 |
| RF      | VAL        |   0.9725 | 0.3996 |         0.2284 |           0.7696 |

Gộp đếm ngoài fold development, 19 biến, RF cố định, cụm leaf 40/8, membership 0,70, purity 0,90. Mỗi lượt bỏ mọi nhóm train chứa ứng dụng giữ lại. RF từ chối dưới 0,85, Hybrid còn yêu cầu là outlier và chưa thoát sớm. Không hiệu chỉnh trên test. Không thể giữ riêng YouTube mà còn đủ sáu lớp huấn luyện vì tất cả Crave đều cùng nhóm YouTube. [Nhật ký](open_set.csv) ghi cả năm trường hợp đó. Sáu phép thử còn lại chưa xác nhận mô hình 7 lớp cộng Unknown trên dữ liệu ngoài.

![hybrid](figures/hybrid.png)
