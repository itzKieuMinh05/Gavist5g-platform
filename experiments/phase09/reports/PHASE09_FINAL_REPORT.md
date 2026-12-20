# Phase 09 · Độ phủ và khả năng khái quát của mô hình GAViST5G

**RF 60 giây có thể phân loại toàn bộ cửa sổ có dữ liệu trên development.** Khi huấn luyện lại với ngưỡng một giây, mô hình offline đúng **7.692/8.165**, đạt **94,21% accuracy** và **0,9424 Macro F1**. Có 131 cửa sổ hoàn toàn rỗng. Trên tổng 8.296 khoảng, độ phủ là **98,42%**, tỷ lệ vừa có dự đoán vừa đúng là **92,72%**. Đây là kiểm định nội bộ trên 86 phiên, 76 nhóm. Cả 26 phiên test lịch sử được cách ly khỏi mọi phép học và chọn lựa mới.

[Quyết định mô hình](MODEL_SELECTION.md) · [Tái lập](EXPERIMENT_REPRODUCIBILITY.md) · [Tóm tắt](EXECUTIVE_SUMMARY.md) · [Kết quả toàn bộ ứng viên](../results/candidate_validation.csv).

## 1–5. Ngưỡng quan sát, Netflix và YouTube

1. Trong test lịch sử có 2.203 khoảng, gồm 69 khoảng rỗng và 2.134 khoảng có ít nhất một giây ghi nhận. Ngưỡng 20 giây giữ 1.124. **1.010 khoảng có từ 1 đến 19 giây** bị loại. Netflix chỉ giữ 3/154 khoảng. Phép đối soát dùng kết quả lịch sử sẵn có.
2. Mỗi ngưỡng mới được huấn luyện trên tập đủ điều kiện của chính ngưỡng đó. Các điều kiện tương đương ở cùng độ dài dùng chung kết quả fit. Tham số RF cố định cho lưới là 32 cây, sâu tối đa 12. Đã chạy 35 tổ hợp trên 5 độ dài và 7 chính sách. SD tổng thể của một giá trị quan sát bằng 0. RTT thiếu, sai phân thiếu cặp liền kề và các tỉ lệ có mẫu số băng thông bằng 0 được giữ NaN. Không dùng skewness hoặc kurtosis. Imputer trung vị chỉ fit trên train của fold.
3. Với 60 giây, ngưỡng một giây nâng độ phủ cửa sổ development từ 54,54% lên 98,42%, độ phủ giây có bản ghi từ 79,84% lên 100%. RF trả nhãn cho mọi cửa sổ đủ điều kiện. Độ phủ nhận nhãn do ngưỡng tự tin là phép đo riêng trong phần open-set. Trên đúng 4.525 cửa sổ đủ 20 giây, RF cũ của lưới đúng 4.414, mô hình huấn luyện rộng hơn đúng 4.345. Lợi ích chính ở số cửa sổ được phục vụ. Accuracy có điều kiện trên hai quần thể riêng lần lượt là 97,55% và 94,21%.
4. Netflix development tăng từ 23 lên 841/841 cửa sổ. Trong số này dự đoán đúng 787.
5. YouTube development tăng từ 1.778 lên 3.635/3.635 cửa sổ không rỗng, đúng 3.316. Còn 19 khoảng rỗng. Các tỷ lệ mới không lấy từ test lịch sử.

| application   | policy   |   candidates |   nonempty |   predicted |   correct |   incorrect |   window_coverage |   nonempty_coverage |   signal_coverage |
|:--------------|:---------|-------------:|-----------:|------------:|----------:|------------:|------------------:|--------------------:|------------------:|
| Netflix       | original |          841 |        841 |          23 |        15 |           8 |            0.0273 |              0.0273 |            0.0826 |
| YouTube       | original |         3654 |       3635 |        1778 |      1740 |          38 |            0.4866 |              0.4891 |            0.6736 |
| Netflix       | one      |          841 |        841 |         841 |       787 |          54 |            1.0000 |              1.0000 |            1.0000 |
| YouTube       | one      |         3654 |       3635 |        3635 |      3316 |         319 |            0.9948 |              1.0000 |            1.0000 |

Bảng sau tính Macro F1 theo bảy nhãn. Khi tính toàn bộ quần thể, từ chối tạo false negative cho nhãn thực. Cột correct_yield dùng đúng mẫu số của từng dòng. Các bảng chi tiết có trong [mọi ngưỡng](../results/observation_policy_comparison.csv), [quần thể chung](../results/common_population_comparison.csv) và [từng lớp theo cả bốn mẫu số](../results/policy_class_metrics.csv).

|   width_s | policy   | population     |   windows |   abstentions |   macro_f1 |   correct_yield |
|----------:|:---------|:---------------|----------:|--------------:|-----------:|----------------:|
|        60 | one      | all_candidates |      8296 |           131 |     0.9315 |          0.9272 |
|        60 | one      | nonempty       |      8165 |             0 |     0.9424 |          0.9421 |
|        60 | one      | eligible       |      8165 |             0 |     0.9424 |          0.9421 |
|        60 | one      | common         |      4525 |             0 |     0.8882 |          0.9602 |
|        60 | original | all_candidates |      8296 |          3771 |     0.6780 |          0.5321 |
|        60 | original | nonempty       |      8165 |          3640 |     0.6890 |          0.5406 |
|        60 | original | eligible       |      4525 |             0 |     0.9087 |          0.9755 |
|        60 | original | common         |      4525 |             0 |     0.9087 |          0.9755 |

![Độ phủ và Macro F1](../figures/coverage_macro_f1_tradeoff.png)

## 6–12. Độ tin cậy, rò rỉ và phụ thuộc điều kiện thu

6. Ở V2, RF offline cho điểm theo lớp như bảng dưới. Netflix thấp nhất trong bảy lớp. Chỉ sáu lớp còn lại khi loại cả hai phía xung đột. Chưa có căn cứ xác nhận khả năng khái quát của cả bảy lớp trên môi trường mới.

| label      |   support |   precision |   recall |     f1 |
|:-----------|----------:|------------:|---------:|-------:|
| Crave      |       737 |      0.8704 |   0.9932 | 0.9278 |
| LOL        |       805 |      0.9736 |   0.9627 | 0.9681 |
| Netflix    |       841 |      0.8122 |   0.9358 | 0.8696 |
| PrimeVideo |       995 |      0.9585 |   0.9739 | 0.9661 |
| TFT        |       748 |      0.9514 |   0.9679 | 0.9596 |
| VAL        |       404 |      0.9581 |   0.9629 | 0.9605 |
| YouTube    |      3635 |      0.9808 |   0.9122 | 0.9453 |

7. Có bằng chứng rò rỉ chéo phiên ở cách chia cũ. Split development hiện tại giữ nhóm tách biệt và bỏ toàn bộ nhóm thuộc test lịch sử. Với ngưỡng một giây có 2.613/75.465 cửa sổ 5 giây trùng chuỗi byte giữa fold, 5/15.867 tại 30 giây và 0/8.165 tại 60 giây. Trùng dấu vết ngắn có thể do ngẫu nhiên hoặc mẫu lưu lượng lặp. Kiểm tra gần trùng dùng cùng vị trí thiếu và lượng byte làm tròn theo thang log 1%, có thể bỏ sót trường hợp sát biên. Không dùng đường dẫn hoặc nhãn làm biến đầu vào.
8. RF offline có Macro F1 train 0,9935 và CV trung bình 0,9383, chênh 0,0552. Khoảng bootstrap 95% của **Macro F1 gộp** là 0,8995–0,9608, từ 1.997/2.000 lần lấy lại nhóm đủ lớp. Đây là bất định theo nhóm điều kiện trên mô hình đã fit. Kiểm định lồng dùng bốn fold ngoài theo 76 nhóm, ba fold trong có đủ các lớp. Tập kiểm định có ít nhất sáu nhóm độc lập cho mỗi ứng dụng trên development. Các fold trùng nhau giữa các họ. Hai cấu hình cho mỗi họ RF/XGBoost/LightGBM, thêm khảo sát thay một tham số RF mỗi lần. Logistic, cây, Dummy, KNN là đối chứng cố định. Đường học thêm nguyên nhóm và giữ đủ lớp.

|   fraction |   groups |   sessions |   train_f1 |   validation_f1 |
|-----------:|---------:|-----------:|-----------:|----------------:|
|     0.2500 |  15.2500 |    19.0000 |     0.9966 |          0.7482 |
|     0.5000 |  28.2500 |    33.0000 |     0.9940 |          0.8918 |
|     0.7500 |  43.0000 |    48.7500 |     0.9938 |          0.9282 |
|     1.0000 |  57.0000 |    64.5000 |     0.9935 |          0.9383 |

9. V1 khôi phục bảy tệp YouTube chồng lấn ở development, V2 giữ Crave theo giả định cũ, V3 bỏ cả hai phía. V3 đáng tin hơn về xuất xứ nhãn và chỉ còn sáu ứng dụng. F1 gộp trên cùng 7.428 cửa sổ sạch lần lượt là 0,9402, 0,9451 và 0,9439. Chưa có căn cứ xác định nhãn đúng cho các cặp. [Bằng chứng từng cặp](label_conflict_audit.md).
10. Chỉ dùng độ dày quan sát đạt Macro F1 0,5870. Bỏ nhóm này khỏi bộ đầy đủ cho 0,8842, so với 0,9424 khi giữ. Các khoảng trống có thông tin dự đoán nhưng có thể phản ánh cả hành vi ứng dụng lẫn cách thu. So sánh quan sát hiện tại chưa tách được tác động nhân quả. [Theo phạm vi, ứng dụng, tháng và nhà mạng](../results/feature_robustness.csv).
11. ARTT được bổ sung qua phép ping cuối phiên. Trong kiểm tra thời gian trên 16 nhóm muộn, loại RTT làm Macro F1 tăng từ 0,8090 lên 0,9625 với cùng cửa sổ và các biến băng thông/thời gian còn lại. Tập này chỉ có LOL, TFT, VAL và YouTube. [Phương thức thu đo](dataset_semantics.md) · [Ngoại suy theo môi trường và từng nhóm](../results/domain_generalization.csv).
12. Hybrid có 288 lượt qua cụm trong 8.165 cửa sổ, không thay đổi nhãn nào so với RF cố định. HDBSCAN riêng chỉ nhận 3,53% cửa sổ. Ngưỡng purity và membership được chọn trong các fold train. Kết quả và bất định của các họ dưới đây dùng cùng 60 giây, V2, 32 biến kể cả missing_ratio.

| model        |   accuracy |   macro_f1 |   mean_fold_f1 |   sd_fold_f1 |   macro_f1_low |   macro_f1_high |   coverage |
|:-------------|-----------:|-----------:|---------------:|-------------:|---------------:|----------------:|-----------:|
| Dummy        |     0.4452 |     0.0880 |         0.0873 |       0.0076 |         0.0658 |          0.1047 |     1.0000 |
| Logistic     |     0.7838 |     0.7609 |         0.7596 |       0.0145 |         0.6718 |          0.8221 |     1.0000 |
| DecisionTree |     0.8709 |     0.8749 |         0.8687 |       0.0112 |         0.8094 |          0.9095 |     1.0000 |
| RF           |     0.9336 |     0.9345 |         0.9309 |       0.0211 |         0.8894 |          0.9552 |     1.0000 |
| XGBoost      |     0.9393 |     0.9375 |         0.9348 |       0.0138 |         0.8896 |          0.9589 |     1.0000 |
| LightGBM     |     0.9329 |     0.9311 |         0.9264 |       0.0170 |         0.8804 |          0.9557 |     1.0000 |
| KNN          |     0.8709 |     0.8274 |         0.8256 |       0.0613 |         0.7487 |          0.8924 |     1.0000 |
| RF_fixed     |     0.9421 |     0.9424 |         0.9383 |       0.0091 |         0.8995 |          0.9608 |     1.0000 |
| HDBSCAN      |     0.0353 |     0.0794 |         0.0809 |       0.0170 |         0.0552 |          0.1005 |     0.0353 |
| Hybrid       |     0.9421 |     0.9424 |         0.9383 |       0.0091 |         0.8995 |          0.9608 |     1.0000 |

![Bỏ nhóm đặc trưng](../figures/feature_ablation_comparison.png)

## 13–18. Thời gian, nhãn chưa thấy và lựa chọn

13. Chọn 10 giây cho nhị phân nhanh, 30 giây cho bảy lớp sớm và 60 giây cho offline. Các cửa sổ có mẫu số khác nhau. Mức chính xác ở 60 giây còn phụ thuộc có sẵn ARTT cuối phiên. So sánh cùng mốc bắt đầu ở mục 14.

| candidate           |   window_s |   accuracy |     f1 |   mean_grouped_cv |   sd_grouped_cv |    gap |   yield_correct |
|:--------------------|-----------:|-----------:|-------:|------------------:|----------------:|-------:|----------------:|
| fast_binary         |         10 |     0.9846 | 0.9805 |            0.9801 |          0.0063 | 0.0043 |          0.8465 |
| fast_application    |         30 |     0.8501 | 0.8537 |            0.8482 |          0.0177 | 0.0832 |          0.8174 |
| online_application  |         60 |     0.8727 | 0.8791 |            0.8732 |          0.0130 | 0.0929 |          0.8590 |
| offline_application |         60 |     0.9421 | 0.9424 |            0.9383 |          0.0091 | 0.0552 |          0.9272 |

14. Adaptive dùng nhãn nhóm sơ bộ ở 10 giây, phân loại ứng dụng ở 30 hoặc 60 giây. Trung bình thời gian chốt ứng dụng 45,25 giây và p95 60 giây. Macro F1 0,8670 so với 0,8636 của RF cố định 60 giây ở cùng thiết kế hiệu chỉnh. Chênh F1 ghép cặp 0.0034 với khoảng mô tả 95% từ 0.0002 đến 0.0070. Lần dự đoán đầu tiên trung bình 16,23 giây có thể mới là nhãn nhị phân. Thí nghiệm này cần xác nhận ngoài mẫu trước khi cân nhắc vận hành. [Các nhánh và hiệu chỉnh](adaptive_window_report.md).
15. Khi lần lượt giữ một ứng dụng chưa thấy, RF có F1 unknown trung bình 0,318 và từ chối nhầm 34,9% cửa sổ thuộc ứng dụng đã biết. HDBSCAN recall unknown 99,4% kèm tỷ lệ từ chối nhầm 87,3%. Hybrid có unknown F1 0,3185. Chưa đạt bằng chứng để chọn bộ từ chối. [Kết quả từng ứng dụng](open_set_report.md).
16. Đã đọc phương pháp, kiểm tra DOI và thử hai bản thích nghi, CNN chuỗi băng thông và self-attention. Cả hai dùng cùng 8.165 cửa sổ nonempty, bốn fold. Phương pháp công bố dùng hướng truyền hoặc KPI O-RAN mà Doris thiếu. Phương pháp địa phương thay đầu vào, kiến trúc, nhãn và chế độ huấn luyện. [Bảng công bố và phép chạy thực](SOTA_REVIEW.md).
17. Đề xuất RF trực tiếp để chủ dự án xem xét. Ở chế độ trực tuyến, RF 30 giây dùng băng thông và động học cho Macro F1 0,8537. Nếu chấp nhận đủ 60 giây, cùng nhóm biến cho 0,8791. RF offline với ARTT cuối phiên đạt 0,9424. Các artifact đã khóa trước mọi phép xác nhận độc lập. [Cấu hình và Pareto](MODEL_SELECTION.md).
18. Còn rủi ro xuất xứ Crave, ít nhóm cho một số lớp, khác biệt mạng và thời điểm, giây thiếu không rõ nguyên nhân, RTT cuối phiên và chưa có bộ thu độc lập. Thay đổi độ phủ khiến đánh giá mới khác quần thể với 98,58% lịch sử. Khoảng bất định chưa hiệu chỉnh cho việc khảo sát nhiều phương án.

## Chi phí cục bộ

Cùng 1.215 mốc development ở fold 0, một CPU logic, cùng kích thước lô và lịch lấy mẫu theo seed. Đối chứng gốc dùng năm biến nhị phân, cửa sổ 30 giây. Benchmark giữ nguyên logic nhánh Hybrid trong source cold. Các mô hình mới có thể dùng nhãn và thời gian quan sát khác nhau. Bảng là kết hợp trích đặc trưng và predict, thời gian fit gồm ba lần. Các dòng của cùng batch và stage dùng cùng vị trí mẫu giữa mô hình. Thời gian mạng và ghi kho không được quan sát.

| model               |   w | task       |   windows |   mean_ms |   sd_ms |   p50_ms |   p95_ms |   p99_ms |   train_mean_s |   artifact_bytes |   peak_process_mib |
|:--------------------|----:|:-----------|----------:|----------:|--------:|---------:|---------:|---------:|---------------:|-----------------:|-------------------:|
| fast_application    |  30 | multiclass |      1215 |    3.0118 |  0.2767 |   2.9592 |   3.4879 |   3.9352 |         1.1142 |           932745 |           248.1445 |
| fast_binary         |  10 | binary     |      1215 |    0.9371 |  0.1714 |   0.9272 |   1.1778 |   1.3971 |         0.4361 |            22698 |           284.7539 |
| offline_application |  60 | multiclass |      1215 |    3.0319 |  0.3535 |   2.9521 |   3.5721 |   4.1830 |         0.5207 |           282110 |           241.9727 |
| online_application  |  60 | multiclass |      1215 |    3.2508 |  0.4970 |   3.0684 |   4.2883 |   4.5376 |         0.6648 |           544769 |           239.0625 |
| original_Hybrid     |  30 | binary     |      1215 |   10.6902 | 22.6546 |   4.4808 |  47.5158 |  97.3846 |         0.4132 |          1081746 |           256.6406 |
| original_RF         |  30 | binary     |      1215 |    3.3735 |  0.7697 |   3.1409 |   4.7830 |   5.6248 |         0.1589 |             8908 |           236.9180 |

Độ trễ bổ sung dưới đây đo từ các hàng fact đã nạp vào RAM, gồm gom theo giây, căn thời gian, tính biến và suy luận. Tổng thời gian giả định cửa sổ đủ độ dài trước khi bắt đầu tính. Số mẫu có thể khác giữa độ dài do tiền tố rỗng. Thử nghiệm dùng chung máy cục bộ với tải hệ điều hành thay đổi, phân vị cao nhạy với lịch CPU.

| model               |   width |   samples |   local_p50_ms |   local_p95_ms |   total_p50_ms |   total_p95_ms |
|:--------------------|--------:|----------:|---------------:|---------------:|---------------:|---------------:|
| fast_application    |      30 |       147 |         8.4404 |        12.4166 |     30008.4404 |     30012.4166 |
| fast_binary         |      10 |       139 |        10.6149 |        26.4764 |     10010.6149 |     10026.4764 |
| offline_application |      60 |       152 |         8.2913 |        18.9053 |     60008.2913 |     60018.9053 |
| online_application  |      60 |       152 |         8.2336 |        10.7130 |     60008.2335 |     60010.7130 |

[Bảng tổng hiệu năng](../results/performance_benchmark.csv) · [Chi phí gom hàng và căn thời gian](../results/in_memory_pipeline_overhead.csv) · [Kế hoạch trình duyệt](PRODUCTION_INTEGRATION_PLAN.md).
