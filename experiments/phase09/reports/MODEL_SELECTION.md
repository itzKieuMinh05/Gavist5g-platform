# Quyết định trên development

Các ứng viên yêu cầu ít nhất một giây thực, từ chối khi rỗng. Ưu tiên độ phủ, yield, tính sẵn có của tín hiệu, thời gian quan sát và chi phí. Bảng Pareto chỉ áp dụng cho bốn ứng viên được benchmark và theo tác vụ. Chọn XGBoost 10 giây cho nhị phân, RF 30 giây dùng băng thông và động học cho đa lớp sớm, RF 60 giây với đủ biến cho offline. RF 60 giây bỏ RTT là lựa chọn khi có thêm thời gian quan sát trực tuyến. V2 giữ Crave theo giả định cũ, vẫn cần nguồn nhãn độc lập trước khi dùng bảy lớp trong thực tế. Chưa có lựa chọn đáng tin cho unknown.

| candidate           |   window_s |     f1 |   mean_grouped_cv |   sd_grouped_cv |    gap |   nonempty_coverage |   yield_correct |   compute_p50_ms | pareto_within_shortlist   |
|:--------------------|-----------:|-------:|------------------:|----------------:|-------:|--------------------:|----------------:|-----------------:|:--------------------------|
| fast_binary         |         10 | 0.9805 |            0.9801 |          0.0063 | 0.0043 |                   1 |          0.8465 |           0.9272 | True                      |
| fast_application    |         30 | 0.8537 |            0.8482 |          0.0177 | 0.0832 |                   1 |          0.8174 |           2.9592 | True                      |
| online_application  |         60 | 0.8791 |            0.8732 |          0.0130 | 0.0929 |                   1 |          0.8590 |           3.0684 | True                      |
| offline_application |         60 | 0.9424 |            0.9383 |          0.0091 | 0.0552 |                   1 |          0.9272 |           2.9521 | True                      |

Tham số, thứ tự biến, seed, checksum và thời điểm khóa ở configs/candidate_lock.json. Artifact joblib đã fit trên development. Không đánh giá xác nhận trên dữ liệu mới trong Phase 09.
