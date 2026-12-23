# Cửa sổ và ARTT

Cấu hình đầy đủ gồm mean_mbps, std_mbps, max_mbps, min_mbps, p50_mbps, p95_mbps, burst_ratio, cv_mbps, dl_bytes_ratio, ul_mbps_mean, pkt_len_mean, pkt_len_std, pkt_len_max, artt_mean, artt_std, artt_p95, artt_jitter, udp_ratio, events_per_sec. Bỏ artt_mean, artt_std, artt_p95, artt_jitter để đánh giá riêng khi chưa có phép ping cuối phiên. Cả hai dùng cùng bin và mẫu. Chỉ cấu hình 15 biến thích hợp để khảo sát dự đoán tại thời điểm đóng cửa sổ. Nguồn đo được xác minh trong [audit](DATA_LEAKAGE_AUDIT.md).

## RF cố định trên development

|   width |   features |   accuracy |     f1 |     sd |
|--------:|-----------:|-----------:|-------:|-------:|
| 10.0000 |    15.0000 |     0.8973 | 0.8836 | 0.0128 |
| 10.0000 |    19.0000 |     0.9680 | 0.9396 | 0.0522 |
| 30.0000 |    15.0000 |     0.9151 | 0.9114 | 0.0088 |
| 30.0000 |    19.0000 |     0.9755 | 0.9414 | 0.0624 |
| 60.0000 |    15.0000 |     0.9388 | 0.9122 | 0.0256 |
| 60.0000 |    19.0000 |     0.9736 | 0.9532 | 0.0337 |

RF 32 cây sâu 8, lá 5, tách 10, sqrt, balanced. Chênh lệch ở 30 s giữa 19 và 15 biến là 3.00 điểm phần trăm Macro F1. Đây là đối chứng giữ nguyên tham số. So sánh giữa độ rộng còn chịu ảnh hưởng bởi tập cửa sổ hợp lệ thay đổi.

## Test lịch sử với cùng RF

|   width |   features |   candidate |     empty |   excluded |     valid |   coverage |   accuracy |   correct_yield |
|--------:|-----------:|------------:|----------:|-----------:|----------:|-----------:|-----------:|----------------:|
| 10.0000 |    19.0000 |  14486.0000 | 2160.0000 |  4736.0000 | 7590.0000 |     0.5240 |     0.9705 |          0.5085 |
| 10.0000 |    15.0000 |  14486.0000 | 2160.0000 |  4736.0000 | 7590.0000 |     0.5240 |     0.8862 |          0.4643 |
| 30.0000 |    19.0000 |   4848.0000 |  238.0000 |  1969.0000 | 2641.0000 |     0.5448 |     0.9814 |          0.5347 |
| 30.0000 |    15.0000 |   4848.0000 |  238.0000 |  1969.0000 | 2641.0000 |     0.5448 |     0.8955 |          0.4878 |
| 60.0000 |    19.0000 |   2437.0000 |   69.0000 |  1089.0000 | 1279.0000 |     0.5248 |     0.9875 |          0.5183 |
| 60.0000 |    15.0000 |   2437.0000 |   69.0000 |  1089.0000 | 1279.0000 |     0.5248 |     0.9461 |          0.4965 |

Coverage = hợp lệ / ứng viên. Accuracy = đúng / hợp lệ. Yield = đúng / ứng viên. Các khoảng thưa vẫn có trong mẫu số yield. [Chi tiết từng ứng dụng](coverage_metrics.csv).

![window_size](figures/window_size.png)
![artt](figures/artt.png)
![coverage_accuracy](figures/coverage_accuracy.png)
