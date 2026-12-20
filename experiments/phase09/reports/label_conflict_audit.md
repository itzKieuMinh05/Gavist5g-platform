# Xung đột nhãn Crave–YouTube

Mười cặp gồm toàn bộ 64.057 bản ghi Crave nằm trong các tệp YouTube lớn hơn khi khớp đa tập theo timestamp, byte và metadata. Chỉ 315 dòng khớp cả RTT. Tương quan byte trên các giây chung vượt 0,99999. Checksum tệp, số giây trùng và từng cặp có trong conflicting_session_pairs.csv. Các bản sao mang nhãn khác nhau và không thể được xác thực độc lập bằng tên tệp. Cả hai phía luôn cùng nhóm, ba cặp thuộc phía test lịch sử hoàn toàn bị cách ly.

**Ưu tiên V3 cho kết luận có nhãn sạch.** Cách xử lý bảo thủ này mất toàn bộ Crave, nên chỉ hỗ trợ sáu lớp. **V2 là phân tích bảy lớp có điều kiện** để duy trì so sánh với dự án. V1 giữ cả hai phía. Chọn theo xuất xứ nhãn trước khi diễn giải điểm số. Dữ liệu gốc giữ nguyên. Các điểm sau đều là RF trên mọi cửa sổ 60 giây có dữ liệu.

| version   |   sessions |   groups |   classes |   windows |   accuracy |   macro_f1 |
|:----------|-----------:|---------:|----------:|----------:|-----------:|-----------:|
| V1        |         93 |       76 |         7 |      8902 |     0.9433 |     0.9389 |
| V2        |         86 |       76 |         7 |      8165 |     0.9421 |     0.9424 |
| V3        |         79 |       69 |         6 |      7428 |     0.9487 |     0.9439 |

| version   |   clean_windows |   macro_f1_on_common_six |   accuracy |
|:----------|----------------:|-------------------------:|-----------:|
| V1        |            7428 |                   0.9402 |     0.9335 |
| V2        |            7428 |                   0.9451 |     0.9370 |
| V3        |            7428 |                   0.9439 |     0.9487 |
