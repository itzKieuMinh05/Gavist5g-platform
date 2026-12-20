# Chi phí suy luận lũy tiến

Cùng 140 mốc fold 0, thứ tự phương án xáo theo mốc, năm mốc làm nóng. Tính cả trích biến, dự đoán và isotonic hợp lệ ở mỗi stage. Đã đối chiếu từng nhãn với OOF. p95 tổng gồm thời gian chờ quan sát.

| strategy   |   n |   mean_ms |   sd_ms |   p50_ms |   p95_ms |   combined_observation_compute_p95_ms |
|:-----------|----:|----------:|--------:|---------:|---------:|--------------------------------------:|
| adaptive   | 140 |    10.932 |   4.036 |   10.173 |   17.910 |                             60017.344 |
| fixed10    | 140 |     4.126 |   2.035 |    3.999 |    6.931 |                             10006.931 |
| fixed30    | 140 |     4.400 |   1.857 |    4.021 |    7.327 |                             30007.327 |
| fixed60    | 140 |     4.604 |   1.738 |    4.165 |    6.768 |                             60006.768 |
