# GAViST5G · Đánh giá mô hình nhận diện lưu lượng từ Doris

**20/12/2026 · Đã hoàn tất đánh giá nội bộ, chờ duyệt trước khi tích hợp.** Phần so sánh với bài báo đã tạm hoãn theo yêu cầu.

[Tóm tắt một trang](executive_summary.md) · [Đối chiếu yêu cầu](professor_feedback_matrix.md) · [Bảng 51 mô hình](../results/final_summary.csv) · [Kế hoạch tích hợp](integration_plan.md) · [Manifest](run_manifest.json)

## Kết luận để ra quyết định

- **Mức 99,91% tái lập được cho phân loại Gaming và Streaming bằng RF khi làm tròn.** Lần chạy mới trên Doris đạt 99,9136% theo cách chia cũ và 99,8710% sau khi tách nhóm phiên. Thiếu dữ liệu lịch sử để xác nhận đúng lần chạy ban đầu. Kết quả Hybrid cũ không lặp lại trên dữ liệu mới.
- **Với bảy ứng dụng, phương án được chọn trước test là RF 60 giây.** Mô hình đúng 1.108/1.124 cửa sổ, accuracy 98,58%, Macro F1 0,9655. Chỉ 51,02% trong 2.203 cửa sổ đạt điều kiện quan sát. Cần đánh giá thêm trên những phiên thưa và mạng mới trước khi quyết định triển khai.
- **Giữ nguyên production.** Chưa có căn cứ để coi điểm test này là chất lượng trên mọi thời điểm hoặc thiết bị. Ba cửa sổ Netflix và một nhóm PrimeVideo chưa đủ để ước lượng độ ổn định của từng ứng dụng.

## 1. Kiểm chứng 99,91%

| Phép đo | Dữ liệu và cách chia | RF | Hybrid |
|---|---|---:|---:|
| Số lưu ngày 03/12/2026 | 53 phiên, 11 phiên test | 1.113/1.114 · 99,9102% | 1.113/1.114 · 99,9102% |
| Chạy lại mã cũ | 122 phiên Doris, xáo theo tên file trong từng nhóm nhãn, 24 phiên test | 2.314/2.316 · 99,9136% | 1.947/2.316 · 84,0674% |
| Giữ RF gốc và đổi giao thức | 112 phiên sau lọc, 26 phiên test theo nhóm | 2.322/2.325 · 99,8710% | Chưa chạy đúng Hybrid cũ ở phép này |

Số lưu thực hiện trên 228.101 sự kiện, 5.081 cửa sổ. Thiếu manifest phiên và bản chụp lịch sử. [Kiểm tra lưu trữ](../results/archived_baseline_check.csv) chỉ xác nhận phép tính từ ma trận. Mã benchmark và mã cold được gọi tách biệt trong bộ nhớ, cùng cho kết quả ở dòng hai. Công thức RF gốc dùng 30 cây, độ sâu 5, năm biến băng thông trên 30 giây. Ba dòng dùng các mẫu số khác nhau.

Hybrid cũ yêu cầu RF có xác suất tối đa ít nhất 1,0 ở nhánh dự phòng. 369 lần trả Unknown gồm 367 Gaming và 2 Streaming. Chỉ tính các trường hợp nhận nhãn sẽ cho 100% với độ phủ 84,07%. Ma trận hai cột bỏ sót các lần từ chối. Trong báo cáo, từ chối không được tính đúng. Hybrid thử nghiệm về sau dùng RF cho mọi trường hợp còn lại. [Chi tiết mã và dữ liệu](original_model_audit.md) · [Ma trận đủ Unknown](../results/original_confusion.csv).

### Vì sao có thể đạt điểm cao?

Trên development 30 giây, cây một ngưỡng chỉ dùng p95 Mbps, học riêng từng fold, đúng 9.404/9.416 (99,8726%). Chỉ dùng trung bình băng thông đạt 99,5752%. Khi bỏ khỏi train các phiên có liên hệ với validation và giữ nguyên mẫu validation, RF gốc mất 3 dự đoán đúng trên 9.416. Băng thông phân biệt mạnh hai nhóm trong tập thu này. Chưa thể quy toàn bộ điểm cao cho rò rỉ hoặc bác bỏ mọi tác động của cách chia. [Kiểm tra cơ chế](binary_mechanism.md) · [Đối chứng ghép cặp](../results/paired_group_purge_delta.csv).

## 2. Dữ liệu, chống rò rỉ và giao thức

Đọc trực tiếp **gavist5g_warehouse.traffic_event_fact** qua SELECT, kiểm tra trước và sau. Tổng 913.987 event_id riêng biệt, 370.202.152.099 byte, từ 10/05 đến 18/09/2024. Đối chiếu thứ tự thời điểm, độ dài và RTT trùng với cả 122 tệp CSV. Đặc trưng và nhãn học đều từ bản chụp Doris. Không suy ra số người dùng từ số tên tệp. [Nguồn mỗi phiên](../results/dataset_inventory.csv) · [Thông số bản chụp](../data/doris_snapshot.json).

- Cách chia theo tên tệp cũ trên kho hiện tại có 9 nhóm liên quan ở cả hai phía. Có 99 cặp chuỗi byte 30 giây khớp chính xác. Bốn cặp Crave–YouTube khác nhãn bị tách đôi. Toàn bộ 64.057 bản ghi trong mười phiên Crave có đối ứng trong mười tệp YouTube lớn hơn nếu bỏ RTT, chỉ 315 dòng khớp cả RTT. Chưa xác định được nhãn thật bằng gói tin.
- Chỉ trong thí nghiệm, loại mười tệp YouTube bao trùm tín hiệu và giữ Crave hẹp hơn theo giả định. Đã chạy thêm phép loại cả hai phía trên sáu lớp còn lại. Gom nhóm liên thông theo khoảng thời gian giao nhau hoặc thông tin trận Global cùng ngày và chỉ số. Quy tắc này có thể gom dư. [Kiểm toán rò rỉ](leakage_audit.md) · [Kiểm tra độ nhạy](../results/conflict_sensitivity.csv).
- Chia trước khi tạo cửa sổ nghiên cứu. Development gồm 86 phiên trong 76 nhóm. Test gồm 26 phiên trong 20 nhóm, đủ bảy nhãn, không trùng nhóm. Các kiểm định ngoài dùng 4 fold theo nhóm, tìm siêu tham số lồng trong 3 fold huấn luyện. Seed gốc 42, chia 45, CV 1061. Không dùng test để chọn biến hay mô hình. Phase 01 từng kiểm toán công thức cũ trên cùng kho nên test này vẫn là kiểm tra nội bộ. [Manifest chia](../results/split_manifest.csv) · [Giao thức](evaluation_protocol.md).
- Không có chuỗi byte khớp chính xác giữa development và test ở 15, 30, 60 giây. Ở 5 và 10 giây có lần lượt 24 và 1 cửa sổ test khớp, nên không suy diễn rằng loại được mọi dạng trùng tín hiệu. [Kiểm tra theo độ dài](../results/all_width_overlap.csv).
- Dùng tổng byte mỗi giây × 8 / 1.000.000 để tính Mbps, lấy trung bình RTT hợp lệ theo giây. Cửa sổ cố định không trượt trong từng phiên. Với W bằng 5, 10, 15, 30, 60 giây cần tương ứng ít nhất 2, 4, 5, 10, 20 giây quan sát. Không coi giây thiếu bằng 0. Chỉ fit điền thiếu, chuẩn hóa và bộ học trên train của từng fold. Loại ID, đường dẫn, timestamp tuyệt đối, metadata mạng và nhãn khỏi đầu vào. [EDA](eda_report.md) · [Đặc tả đặc trưng](feature_spec.md).

## 3. Quyết định đã khóa và kết quả test

Đánh giá 28 cấu hình theo họ mô hình và tác vụ bằng CV lồng. Phase 05 chạy 226 cấu hình cố định gồm 210 chính và 16 kiểm tra độ nhạy, tổng 904 lượt fit theo fold. Cấu hình phải có đủ phiên và trả nhãn cho mọi cửa sổ đạt điều kiện. Trong khoảng 0,01 Macro F1 trung bình bốn fold so với tốt nhất, ưu tiên cửa sổ ngắn rồi chi phí lô 128 trên development. Trong biên 5% của chi phí nhỏ nhất, ưu tiên Macro F1, dung lượng rồi ID. Việc xét nhiều cấu hình có thể gây lạc quan ở CV.

[Quyết định](pretest_decision.md) và [khóa mô hình](../configs/model_lock.json) lúc 13:00:02 UTC đi trước [lần dự đoán test](../evaluation/test_pass.json) từ 13:00:19 đến 13:00:26 UTC. Có 51 cấu hình đã định trước, mỗi cấu hình được chấm một lần. Đo tốc độ sau đó chỉ phát lại và kiểm tra nhãn. Dấu ★ chỉ phương án chọn trước cho từng tác vụ. RF trực tiếp 60 giây cũng là lựa chọn chung cho ứng dụng.

| Mô hình                     | Đúng / chấm   | Accuracy   | Đủ dữ liệu   |   Macro F1 |   Balanced acc. |
|:----------------------------|:--------------|:-----------|:-------------|-----------:|----------------:|
| 2 lớp · RF gốc 30 s         | 2322 / 2325   | 99.87%     | 53.06%       |     0.9985 |          0.9984 |
| 2 lớp · XGBoost 10 s ★      | 6831 / 6883   | 99.24%     | 52.57%       |     0.9914 |          0.9936 |
| 2 lớp · RF 30 s             | 2323 / 2325   | 99.91%     | 53.06%       |     0.9990 |          0.9987 |
| 2 lớp · Hybrid 30 s         | 2324 / 2325   | 99.96%     | 53.06%       |     0.9995 |          0.9993 |
| 7 lớp · RF A 30 s           | 2025 / 2325   | 87.10%     | 53.06%       |     0.7859 |          0.8428 |
| 7 lớp · RF đầy đủ 30 s      | 2216 / 2325   | 95.31%     | 53.06%       |     0.8922 |          0.9128 |
| 7 lớp · RF CV lồng 30 s     | 2229 / 2325   | 95.87%     | 53.06%       |     0.8980 |          0.9152 |
| 7 lớp · Hybrid CV lồng 30 s | 2229 / 2325   | 95.87%     | 53.06%       |     0.8980 |          0.9152 |
| 2 tầng · XGBoost 30 s ★     | 2210 / 2325   | 95.05%     | 53.06%       |     0.8844 |          0.9110 |
| 7 lớp · RF 60 s ★           | 1108 / 1124   | 98.58%     | 51.02%       |     0.9655 |          0.9815 |
| 7 lớp · Hybrid 60 s         | 1108 / 1124   | 98.58%     | 51.02%       |     0.9655 |          0.9815 |

RF gốc và RF A dùng năm biến nhưng tham số khác nhau. Các dòng CV lồng dùng siêu tham số chọn trong tập huấn luyện. RF đầy đủ cố định sử dụng 60 cây sâu tối đa 12, tối thiểu ba mẫu mỗi lá. Cả hai cấu hình bảy lớp 60 giây đều dùng 31 biến. Không dùng điểm test để đổi lựa chọn sang mô hình khác. [Kết quả đầy đủ](../results/final_test_metrics.csv) · [Danh mục cấu hình](../results/locked_registry.csv).

### Khoảng cách Macro F1

| Mô hình                     |   Train |     CV |   SD CV |   Train − CV |   Test |   Test − CV |
|:----------------------------|--------:|-------:|--------:|-------------:|-------:|------------:|
| 2 lớp · XGBoost 10 s ★      |  0.9927 | 0.9899 |  0.0034 |       0.0028 | 0.9914 |      0.0014 |
| 2 lớp · RF 30 s             |  0.9999 | 0.9994 |  0.0002 |       0.0004 | 0.9990 |     -0.0004 |
| 2 lớp · Hybrid 30 s         |  0.9998 | 0.9998 |  0.0003 |       0.0000 | 0.9995 |     -0.0003 |
| 7 lớp · RF A 30 s           |  0.9061 | 0.8210 |  0.0520 |       0.0851 | 0.7859 |     -0.0350 |
| 7 lớp · RF đầy đủ 30 s      |  0.9895 | 0.9088 |  0.0363 |       0.0807 | 0.8922 |     -0.0166 |
| 7 lớp · RF CV lồng 30 s     |  0.9834 | 0.8955 |  0.0622 |       0.0880 | 0.8980 |      0.0026 |
| 7 lớp · Hybrid CV lồng 30 s |  0.9835 | 0.8902 |  0.0585 |       0.0933 | 0.8980 |      0.0078 |
| 2 tầng · XGBoost 30 s ★     |  0.9954 | 0.9114 |  0.0463 |       0.0840 | 0.8844 |     -0.0270 |
| 7 lớp · RF 60 s ★           |  0.9981 | 0.9267 |  0.0350 |       0.0714 | 0.9655 |      0.0388 |
| 7 lớp · Hybrid 60 s         |  0.9980 | 0.9267 |  0.0350 |       0.0713 | 0.9655 |      0.0388 |

Train và CV là trung bình các fold ngoài. SD là độ lệch chuẩn giữa các fold. Test gộp cửa sổ từ các phiên giữ riêng sau khi fit lại trên development. Chênh lệch test và CV còn phụ thuộc thành phần phiên, số nhóm, độ phủ và cỡ tập train. RF gốc chỉ có điểm ngoài fold gộp ở phép đối chứng riêng nên không điền vào cột trung bình fold. [Train, CV và độ lệch](../results/overfitting_analysis.csv) · [CV theo từng mô hình](training_report.md).

## 4. Bảy ứng dụng và giới hạn độ phủ

![Độ phủ từng ứng dụng trên tập test](../figures/summary/application_coverage.png)

| Ứng dụng   |   Nhóm |   Phiên |   Tổng |   Giữ | Tỷ lệ giữ   |   Đúng |   Precision |   Recall |     F1 |
|:-----------|-------:|--------:|-------:|------:|:------------|-------:|------------:|---------:|-------:|
| Crave      |      3 |       3 |    234 |   101 | 43.16%      |    101 |      1.0000 |   1.0000 | 1.0000 |
| LOL        |      3 |       7 |    543 |   475 | 87.48%      |    468 |      0.9957 |   0.9853 | 0.9905 |
| Netflix    |      2 |       2 |    154 |     3 | 1.95%       |      3 |      0.7500 |   1.0000 | 0.8571 |
| PrimeVideo |      1 |       1 |     55 |    19 | 34.55%      |     18 |      1.0000 |   0.9474 | 0.9730 |
| TFT        |      3 |       3 |    212 |   207 | 97.64%      |    205 |      0.9447 |   0.9903 | 0.9670 |
| VAL        |      3 |       3 |    117 |   105 | 89.74%      |    100 |      1.0000 |   0.9524 | 0.9756 |
| YouTube    |      6 |       7 |    888 |   214 | 24.10%      |    213 |      0.9953 |   0.9953 | 0.9953 |

RF 60 giây cho balanced accuracy 0,9815, weighted F1 0,9859, accuracy trung bình khi mỗi phiên có trọng số bằng nhau 98,74%. Phiên thấp nhất đạt 90,91%. Bỏ phiếu nhãn theo cả phiên đúng 26/26, nhưng cách này phải đợi nhiều cửa sổ và mỗi tệp chỉ có một nhãn. Không dùng điểm bỏ phiếu để mô tả dự đoán tức thời.

Trong 16 lỗi, LOL thành TFT 7 lần, TFT thành LOL 2 lần, VAL thành TFT 5 lần, PrimeVideo thành YouTube 1 lần và YouTube thành Netflix 1 lần. Netflix có cả ba cửa sổ thực đều đúng nhưng nhận thêm một dự đoán sai từ YouTube, nên precision 0,75. Phân cấp XGBoost ở 30 giây sai 115 lần, trong đó 1 lỗi cổng và 114 lỗi ở mô hình con khi đã chọn đúng nhóm. Phân biệt các ứng dụng cùng loại là phần khó nhất. [Ma trận](../results/final_test_confusion.csv) · [Lỗi từng phiên](../results/final_test_sessions.csv) · [Lỗi phân cấp](../results/final_test_hierarchy.csv).

![Ma trận nhầm lẫn của ứng viên bảy ứng dụng](../figures/learning_curves/test_application_confusion.png)

**Mẫu số quyết định cách hiểu kết quả.** Trong 2.203 khoảng từ đầu đến cuối từng phiên kể cả biên và khoảng rỗng, 1.124 đủ dữ liệu, chiếm 81,77% số giây có bản ghi. Có 1.108 khoảng đúng, 16 sai và 1.079 chưa chấm. Tỷ lệ vừa có kết quả vừa đúng trên mọi khoảng là 50,30%. Chất lượng trên các khoảng chưa chấm vẫn chưa biết. Không có dữ liệu Apple TV để huấn luyện hoặc đánh giá.

Lấy lại nguyên nhóm 2.000 lần cho khoảng phân vị 95% của accuracy **97,38–99,40%**. Khoảng Macro F1 **0,9058–0,9902** có điều kiện trên 918 lần giữ đủ bảy nhãn. Một nhóm PrimeVideo khiến nhiều lần lấy mẫu thiếu lớp và không cho phép suy ra biến thiên giữa các phiên của lớp này. Khoảng trên không bao gồm bất định do huấn luyện lại. [Độ nhạy theo nhóm](../results/final_test_group_influence.csv) · [Độ phủ gắn với số đo từng lớp](../results/application_test_coverage.csv).

## 5. Đặc trưng và độ dài cửa sổ

Các bảng sau chỉ dùng development, cùng RF cố định, 86 phiên và bốn fold. A là năm biến băng thông gốc. B mở rộng phân vị và độ phân tán. C gồm sáu thống kê RTT và số giây RTT hợp lệ. C_signal bỏ biến đếm. D gồm đặc trưng diễn biến theo thời gian và khoảng trống. ABD loại toàn bộ RTT, kể cả sai phân RTT.

### Bỏ và thêm nhóm đặc trưng tại 30 giây

| Bộ biến   |   Số biến |   Accuracy CV |   Macro F1 CV |   SD CV |   Macro F1 train |
|:----------|----------:|--------------:|--------------:|--------:|-----------------:|
| A         |         5 |        0.8804 |        0.8210 |  0.0520 |           0.9061 |
| AB        |        14 |        0.9069 |        0.8495 |  0.0538 |           0.9341 |
| C_signal  |         6 |        0.6013 |        0.5280 |  0.0512 |           0.8928 |
| C         |         7 |        0.6166 |        0.5430 |  0.0558 |           0.8974 |
| ABC       |        21 |        0.9229 |        0.8785 |  0.0658 |           0.9889 |
| ABD       |        23 |        0.9393 |        0.8916 |  0.0407 |           0.9484 |
| ABCD      |        31 |        0.9513 |        0.9088 |  0.0363 |           0.9895 |

Khi thêm thông tin thời gian vào ABC, Macro F1 trung bình tăng từ 0,8785 lên 0,9088. Trên cùng 9.416 dự đoán ngoài fold gộp, chênh lệch ghép cặp là +0,0360, khoảng bootstrap 95% từ +0,0068 tới +0,0725. Bổ sung RTT vào ABD cho +0,0260 trên dự đoán gộp, khoảng từ −0,0194 đến +0,0705. Bằng chứng cho RTT riêng yếu hơn. Các biến về khoảng trống còn phản ánh cách thu dữ liệu. Các khoảng mô tả chưa hiệu chỉnh theo số phép thử. [Mọi phép bỏ biến](../results/feature_ablation.csv) · [Đối chiếu cặp](../results/paired_ablation_effects.csv).

### Thời gian quan sát với đủ 31 đặc trưng

|   Giây |   Cửa sổ | Giữ cửa sổ   | Giữ giây   |   Macro F1 CV |   SD CV |   F1 trên giây chung |
|-------:|---------:|:-------------|:-----------|--------------:|--------:|---------------------:|
|      5 |    56601 | 57.41%       | 91.77%     |        0.7120 |  0.0798 |               0.6581 |
|     10 |    25950 | 52.60%       | 84.29%     |        0.7766 |  0.0793 |               0.7221 |
|     15 |    19808 | 60.16%       | 87.43%     |        0.8246 |  0.0624 |               0.7787 |
|     30 |     9416 | 57.06%       | 82.63%     |        0.9088 |  0.0363 |               0.8824 |
|     60 |     4525 | 54.54%       | 79.84%     |        0.9267 |  0.0350 |               0.9187 |

Mỗi độ dài có số cửa sổ và độ phủ khác nhau. Cột cuối tính Macro F1 trên 165.055 giây quan sát chung bằng gán dự đoán của cửa sổ cho từng giây được giữ. RF 60 giây có điểm cao nhất trong bảng này và vẫn dẫn trên phần thời gian chung. Nếu cần ra nhãn trước 60 giây phải đánh giá lại theo ràng buộc đó. Đối với nhị phân, quy tắc chọn chấp nhận giảm tối đa 0,01 Macro F1 đã chọn XGBoost 10 giây. [Các cấu hình theo độ dài](../results/window_size_comparison.csv).

![Hiệu quả và độ phủ theo thời gian quan sát](../figures/learning_curves/window_tradeoff.png)

### Kiểm tra cửa sổ thưa

Ở development, RF 60 giây đã học trên cửa sổ đủ điều kiện có Macro F1 gộp 0,9165. Chấm riêng phần có dữ liệu nhưng dưới ngưỡng cho 0,5053. Chấm mọi khoảng không rỗng cho 0,8210. Khi cả train và validation dùng mọi khoảng không rỗng, điểm gộp là 0,9320 trên 8.165 cửa sổ. Đây là tín hiệu đáng nghiên cứu cho các phiên thưa. Phép kiểm tra này không tham gia chọn mô hình hay chạy thêm test. Cần khóa lại quy tắc và dùng đợt thu mới để xác nhận. [Kết quả độ nhạy](../results/coverage_sensitivity.csv).

## 6. Học quá khớp và khả năng khái quát

- Với RF 30 giây đủ biến, xáo ngẫu nhiên theo cửa sổ cho Macro F1 bảy lớp 0,9605, chia nhóm được 0,9088. Ở nhị phân cả hai đều xấp xỉ 0,9994. Trong 20 lần xáo nhãn nguyên nhóm, Macro F1 gộp trung bình giảm còn 0,1203 cho bảy lớp và 0,5461 cho nhị phân. Đây là đối chứng âm, không suy thành xác suất kiểm định. [Cách chia](../results/split_sensitivity.csv) · [Xáo nhóm](../results/rf_group_shuffle.csv).
- Khi số phiên train trung bình tăng từ 16,25 lên 64,5, Macro F1 CV của RF bảy lớp 30 giây tăng từ 0,6961 lên 0,9088. Khoảng cách train trừ CV giảm từ 0,2982 về 0,0807. Năm lần chia nhóm khác cho Macro F1 gộp trung bình khoảng 0,9016, độ lệch chuẩn 0,0178. RF 60 giây vẫn có khoảng cách train trừ CV 0,0714. Có dấu hiệu học theo đặc điểm từng phiên. [Đường học](../results/learning_curves_summary.csv) · [Lặp lại theo nhóm](../results/repeated_group_results.csv).
- Huấn luyện trước tháng 8 và chấm trên 24 phiên muộn hơn chỉ có chung LOL, TFT, VAL, YouTube. Khi train có đủ bảy ứng dụng, RF 30 giây với RTT cho Macro F1 bốn lớp hiện diện 0,8197 và accuracy 73,15%. Loại RTT cho 0,9606 và 96,01%. Trong môi trường kết hợp chưa thấy gồm 18 phiên, điểm tương ứng 0,9579 và 0,9613. Chưa thể kết luận tác động nhân quả của RTT hoặc mức khái quát cho cả bảy lớp ở miền mới. [Kết quả theo môi trường và thời điểm](../results/context_time_challenges.csv) · [Phân tích](development_diagnostics.md).

![Đường học theo số phiên](../figures/learning_curves/sessions_macro_f1.png)

## 7. Độ chính xác và chi phí

CPU AMD Ryzen 7 5700U, RAM 15,34 GiB, một luồng và CPU logic 8 trong benchmark. Mỗi mô hình fit lại năm lần sau làm nóng. Mỗi phép đo suy luận làm nóng 12 lần rồi đo 420 lần đơn và 180 lô 128 mẫu dùng cùng lịch theo độ dài. Từ ma trận theo giây đã căn tới nhãn, gồm tính đặc trưng và dự đoán. Các cột p50, p95 đo một cửa sổ. Đỉnh bộ nhớ gồm cả tiến trình. Chi phí fit chưa bao gồm tìm siêu tham số.

| Mô hình                     |   Fit (s) |   p50 (ms) |   p95 (ms) |   Cửa sổ/s · lô 128 |   Tệp (MiB) |   Đỉnh tiến trình (MiB) |
|:----------------------------|----------:|-----------:|-----------:|--------------------:|------------:|------------------------:|
| 2 lớp · RF gốc 30 s         |     0.208 |      2.617 |      5.191 |           45349.323 |       0.011 |                 207.156 |
| 2 lớp · XGBoost 10 s ★      |     0.378 |      1.290 |      2.034 |           79125.335 |       0.024 |                 227.145 |
| 2 lớp · RF 30 s             |     0.770 |      6.286 |     12.812 |           17869.328 |       0.029 |                 213.664 |
| 2 lớp · Hybrid 30 s         |     2.275 |      3.933 |     11.410 |            3766.151 |       3.131 |                 219.387 |
| 7 lớp · RF A 30 s           |     1.006 |      3.826 |      4.668 |           24132.328 |       1.123 |                 212.102 |
| 7 lớp · RF đầy đủ 30 s      |     1.739 |      4.995 |      8.680 |           19843.314 |       0.575 |                 215.633 |
| 7 lớp · RF CV lồng 30 s     |     2.214 |      6.733 |     10.551 |           14538.257 |       0.855 |                 216.922 |
| 7 lớp · Hybrid CV lồng 30 s |     3.370 |      7.802 |     14.920 |            5573.902 |       3.960 |                 222.605 |
| 2 tầng · XGBoost 30 s ★     |     1.734 |      3.056 |      7.276 |           16224.487 |       0.146 |                 217.191 |
| 7 lớp · RF 60 s ★           |     0.779 |      4.960 |      7.000 |           16025.180 |       0.246 |                 225.312 |
| 7 lớp · Hybrid 60 s         |     1.542 |      6.172 |     10.357 |            5277.626 |       2.662 |                 230.199 |

RF và Hybrid 60 giây dự đoán cùng nhãn cho cả 1.124 mẫu bảy lớp. Hybrid nhận qua cụm 109 mẫu và dùng RF cho 1.015 mẫu. Kiểm tra xen kẽ cùng đầu vào cho tỷ số thời gian Hybrid/RF trung vị khoảng 1,15 lần khi chạy đơn và 3,07 lần khi chạy lô. Ở 30 giây bảy lớp với CV lồng, mọi cửa sổ qua nhánh RF. Ở nhị phân 30 giây, Hybrid CV lồng đúng thêm một cửa sổ và có p50 đơn thấp hơn, nhưng thông lượng lô thấp hơn RF. Chưa có lợi ích nhất quán để chọn Hybrid cho bảy ứng dụng. [Phân tuyến](../results/paired_hybrid_benchmark.csv) · [Đo xen kẽ](../results/interleaved_latency.csv).

![Đánh đổi độ chính xác và thời gian tính](../figures/benchmark/accuracy_latency.png)

Các lần phát lại đo riêng dự đoán và đo kết hợp cho 2.392.920 nhãn trùng khớp dự đoán đã khóa. Ngoài ra đã đo phát lại sự kiện trong bộ nhớ cho bảy mô hình. Số lần phát lại không tăng số phiên kiểm tra. Thông lượng lô và độ trễ một mẫu không bao gồm chờ đóng cửa sổ, Kafka, truy vấn Doris, I/O hoặc dashboard. Không dùng số này làm cam kết độ trễ hệ thống. [Phương pháp](benchmark_methodology.md) · [Huấn luyện](../results/training_benchmark.csv) · [Suy luận](../results/inference_benchmark.csv) · [Phát lại](../results/offline_replay.csv).

## 8. Phạm vi và quyết định

| Phase | Trạng thái | Kết quả |
|---|---|---|
| 01 | PARTIAL | Tái lập mức làm tròn RF. Thiếu bản chụp lịch sử. |
| 02 | PASS | Cách ly nhóm và khóa giao thức sau xử lý chồng lấn. |
| 03 | PASS | Đặc trưng cho năm độ dài và thống kê độ phủ. |
| 04 | PASS | Đánh giá nhị phân, bảy lớp và hai tầng trên development. |
| 05 | PASS | Đánh giá bỏ biến, đổi nhóm và một lần chấm test theo danh sách khóa. |
| 06 | PASS | Đo chi phí và xác nhận dự đoán phát lại. |
| 07 | PARTIAL | Tạm hoãn so sánh bài báo theo yêu cầu. Chỉ lưu [nhật ký tìm kiếm](search_log.md), không kết luận về SOTA. |
| 08 | PASS theo phạm vi mới | Đối soát từ dữ liệu đã lưu, tổng hợp và lập kế hoạch chờ duyệt. |

**Quyết định đề xuất** là giữ các ứng viên đã khóa trong môi trường nghiên cứu. Ưu tiên xác minh nhãn Crave–YouTube, thu thêm nhóm độc lập cho các ứng dụng thưa và kiểm tra mô hình trên mốc thời gian khác. Chưa thay thế mô hình hoặc thay đổi nền tảng. [Kế hoạch và điều kiện khôi phục](integration_plan.md).

### Kiểm tra kết quả

[Script kiểm tra](../scripts/08_audit.py) xác minh lại checksum theo phase, khóa mô hình, số phiên và nhóm, độ phủ, ma trận, các chỉ số từ dự đoán đã lưu, đơn vị đo và môi trường. Đã đối chiếu 88 tệp được kiểm kê trước thí nghiệm cùng 122 CSV nguồn. Không fit hoặc gọi dự đoán khi tổng hợp.


## Tái lập Phase 08

Các lệnh theo thứ tự tạo bản mới, sau khi có đủ đầu ra giai đoạn trước và các tài liệu tĩnh. Với bản đã hoàn thành, chỉ chạy 08_audit.py để kiểm tra ngoại tuyến. Các lệnh sinh tệp không ghi đè.

Seed gốc 42. Chạy tuần tự, giới hạn 1 luồng tính toán trên AMD Ryzen 7 5700U with Radeon Graphics (15.34 GiB RAM), Python 3.12.10. Phiên bản đầy đủ trong [reproducibility.json](../results/reproducibility.json) và [tệp khóa](../configs/requirements.lock). Lệnh từ thư mục gốc, dùng môi trường riêng.

~~~powershell
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/08_audit.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/08_summary.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/08_report.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/08_seal.py
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/08_audit.py
~~~
