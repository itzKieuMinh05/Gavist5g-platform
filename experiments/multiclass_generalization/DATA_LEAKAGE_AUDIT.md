# Kiểm toán rò rỉ dữ liệu

[Chuẩn bị dữ liệu](../prepare_colab_dataset.py) tổng hợp theo giây. [Notebook](../GAViST5G_8Class_SOTA_Colab.ipynb) và [mã sinh notebook](../build_colab_notebook.py) tạo cửa sổ không chồng, bù trung vị và chuẩn hóa bằng train, ánh xạ cụm qua kiểm tra nội bộ. RF cũ 100 cây sâu 12, LightGBM 250 cây 31 lá tốc độ 0,06. Đã đối chiếu [bảng thí nghiệm](../results/exp2_sota_benchmark.csv) với [báo cáo](../../report_updated/coldpath.tex) tại 30 s. Bốn cặp accuracy/F1 của LGBM, Hybrid LGBM, RF và Hybrid RF lần lượt 99,16/97,11, 99,09/97,06, 97,47/92,04 và 97,47/92,04 phần trăm. Đây là số công bố nội bộ cho 7 nhãn. [Bài chạy cục bộ](../run_local_8class_check.py), [OOD](../run_external_ood_test.py), [artifact Phase 09](../phase09/models/) và [luồng production](../../scripts/run_cold_ml.py) khác giao thức. Không nạp artifact cũ vào nghiên cứu.

## Phát hiện

- Không thấy chia cùng session_id ở hai phía trong bộ chia cũ. Tuy vậy khi tái dựng seed 42 với 3.079 cửa sổ test, có 6 nhóm liên quan đi qua ranh giới, hai nhóm có xung đột nhãn. [Đếm](legacy_audit.csv).
- Đã kiểm 7.381 cặp tệp. So đa tập hash 64 bit của Time, Source, Destination, Protocol, Length, bỏ ARTT và địa lý. Không có cặp trùng toàn bộ đa tập hai chiều. Có 10 cặp chứa đủ 100% sự kiện của phía nhỏ hơn, tương quan byte trên giây chung trên 0,99999. Cả 10 là Crave và YouTube. Không phân xử nhãn. Hash có xác suất va chạm và tiêu chí không phát hiện mọi phép dịch đồng hồ.
- [Audit](duplicate_audit.csv) nối cặp nếu giao đa tập đạt 80% phía nhỏ hơn hoặc có ít nhất 60 giây chung với Pearson ≥ 0,995. Hợp bắc cầu với 19 cạnh chồng giờ và 15 cạnh cùng chỉ số trận global cùng ngày trong [audit trước](../results/group_edges.csv). Đây là quy tắc phòng ngừa, không chứng minh mọi cạnh cùng người dùng.
- [Chuỗi byte](trajectory_pairs.csv) theo cách của [Phase 02](../scripts/02_leakage.py) đòi cùng vị trí giây thiếu và tỷ số byte+1 từng giây trong hệ số 1,01. Fold −1 là split notebook, 0–4 là outer, 5 là test. 30 s giảm từ 58 cặp trùng và 89 cặp gần trùng tính cả trùng xuống 0 ở từng fold và test. Còn một cặp trùng và 26 cặp gần trùng ở test 10 s. [Ba vector trùng giữa nhóm](collisions.csv) với 15 đặc trưng thuộc VAL, tín hiệu ngắn 95 byte/sự kiện. Tương đồng tín hiệu không đủ chứng minh cùng phiên. Cần thận trọng với 10 s.
- Feature đầu vào chỉ lấy danh sách công bố, không có định danh, nhãn, IP hoặc timestamp tuyệt đối. Hướng truyền suy ra từ địa chỉ private ở bước tổng hợp, vẫn có thể phản ánh môi trường. Không thấy bằng chứng scaler hoặc trung vị dùng test. Chưa kiểm soát mọi tương quan nhà mạng và thiết bị.
- [Tác giả dữ liệu](https://www.researchgate.net/publication/392038832_Descriptor_Gaming_And_Video_Streaming_Traffic_for_5G_Dataset_GAViST5G) mô tả ping máy chủ mười lần cuối phiên. ARTT đưa thông tin tương lai vào dự đoán sớm. Tập 15 biến chỉ dùng tín hiệu tới lúc đóng cửa sổ, chưa xác nhận bằng replay thời gian thực. Chia nhóm không kiểm định ngoại suy thời gian.
- Notebook so nhiều tham số và mô hình trên cùng test. Chọn điểm cao nhất có rủi ro thiên lệch. Không có căn cứ để kết luận có chủ ý chọn seed. Tập lịch sử vẫn bị phơi lộ ở cấp nghiên cứu.

## Chạy lại trên đúng 3.079 cửa sổ cũ

| protocol      |   features | model   |   train |   test |   shared |   accuracy |     f1 |
|:--------------|-----------:|:--------|--------:|-------:|---------:|-----------:|-------:|
| original      |         19 | RF      |   10025 |   3079 |        6 |     0.9747 | 0.9204 |
| original      |         19 | LGBM    |   10025 |   3079 |        6 |     0.9916 | 0.9711 |
| original      |         15 | RF      |   10025 |   3079 |        6 |     0.9396 | 0.9159 |
| original      |         15 | LGBM    |   10025 |   3079 |        6 |     0.9383 | 0.9049 |
| purge_related |         19 | RF      |    8896 |   3079 |        0 |     0.9760 | 0.9392 |
| purge_related |         19 | LGBM    |    8896 |   3079 |        0 |     0.9890 | 0.9722 |
| purge_related |         15 | RF      |    8896 |   3079 |        0 |     0.9406 | 0.8982 |
| purge_related |         15 | LGBM    |    8896 |   3079 |        0 |     0.9506 | 0.9217 |

Purge chỉ bỏ các nhóm train có quan hệ test cũ. Phép đối chứng này chạy sau khi khóa lựa chọn. Chênh lệch bao gồm giảm lượng train, không phân lập quan hệ nhân quả. Không trộn với xếp hạng mới.

## Độ nhạy nhãn ở 30 s, RF cố định

|   features | control         |   accuracy |     f1 |
|-----------:|:----------------|-----------:|-------:|
|         15 | common_removed  |     0.9802 | 0.9620 |
|         15 | common_retained |     0.9795 | 0.9685 |
|         15 | omit_Crave      |     0.9801 | 0.9599 |
|         15 | omit_YouTube    |     0.9777 | 0.9654 |
|         15 | omit_both       |     0.9802 | 0.9620 |
|         19 | common_removed  |     0.9775 | 0.9544 |
|         19 | common_retained |     0.9725 | 0.9336 |
|         19 | omit_Crave      |     0.9755 | 0.9414 |
|         19 | omit_YouTube    |     0.9768 | 0.9539 |
|         19 | omit_both       |     0.9775 | 0.9544 |

Omit chỉ bỏ phía được nêu trong 10 cặp ở cả hai phía của mỗi fold. Bỏ Crave hoặc cả cặp làm mất một lớp. Common luôn chấm trên cùng 6 lớp không xung đột, giữ hoặc loại các cặp khỏi train. Điểm của 6 và 7 lớp không so trực tiếp.
