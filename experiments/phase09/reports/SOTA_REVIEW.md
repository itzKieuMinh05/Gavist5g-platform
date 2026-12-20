# Đối chiếu công bố 2022–2026

Tra cứu theo GAViST5G, gaming, streaming, statistical features, real-time, open-set và O-RAN. Đối chiếu các lượt tìm trước trong experiments/configs/literature_queries.json, metadata DOI và nội dung bài. Hai nghiên cứu có phép đo rõ và dùng chuỗi số theo thời gian được chọn. Bài mô tả GAViST5G dùng để xác minh nguồn dữ liệu. Không tìm được phép đo công bố trên đúng manifest này.

- Chmieliauskas và Paulikas dùng CNN với chuỗi byte theo hướng truyền. Điểm công bố 77,2% ở 60 giây chỉ dùng downlink cho hai nhãn. GAViST5G ở đây có tổng byte, bảy nhãn và cách chia theo nhóm. [Toàn văn, mục 2.4 và bảng 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC10007105/).
- Belgiovine và cộng sự phân loại dịch vụ qua 17 KPI vô tuyến. Mô hình đạt trên 99% ở phép chia offline với 64 bước và khoảng 90% trung bình khi phát lại trực tuyến. [Toàn văn, mục III–IV và bảng I–II](https://www.conf-icnc.org/2024/papers/p1054-belgiovine.pdf).

Hai bản thích nghi dùng log băng thông và mặt nạ quan sát. Giá trị trung tính sau chuẩn hóa chỉ đi kèm mặt nạ thiếu. Chuẩn hóa fit trên train. Bản CNN dùng ba tầng kernel 3, tám kênh, ReLU, pooling, bỏ batch normalization. Bản attention rút gọn còn một head, residual và pooling, không có thông tin vị trí hoặc bộ KPI. Cả hai dùng tám epoch Adam với cùng nhóm. Xem verified_papers.csv cho các trường trích xuất. Thiếu đầu vào gốc, nhãn và split khiến tái lập chính xác trên Doris bất khả thi. Thời gian chạy cục bộ dưới đây chỉ thuộc bản thích nghi.

| paper           |   mean_fold_f1 |   mean_fold_accuracy |   train_s |
|:----------------|---------------:|---------------------:|----------:|
| Bitstream Shape |         0.7054 |               0.7999 |    2.8214 |
| MEGATRON        |         0.4508 |               0.6526 |   10.0819 |
