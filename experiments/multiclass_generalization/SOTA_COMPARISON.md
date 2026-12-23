# Đối chiếu nghiên cứu

Đã đọc trực tiếp [Fei và cộng sự, Real-time Traffic Classification for 5G NSA Encrypted Data Flows With Physical Channel Records, 2023](https://arxiv.org/pdf/2307.07756), mục IV–V, trang 5–6.

- Công bố trên khoảng 170.000 bản ghi kênh vật lý, hai loại lưu lượng duyệt web và video YouTube. Máy AMD EPYC-7302, Python 3.9.16. Với cửa sổ 10 ms và ngưỡng lọc 150 TB trên mỗi subframe, bài báo mô tả LightGBM, XGBoost và CatBoost đạt trên 95% accuracy ở phần thảo luận Hình 7.
- Theo văn bản giải thích Hình 9, tăng ngưỡng từ 75 lên 300 làm accuracy LightGBM tăng từ 92% lên 96%. Các con số này được tác giả nêu trực tiếp. Không ước lượng thêm từ độ cao cột.
- **LightGBM** dự đoán hơn 2.000 mẫu trong dưới 1 giây. Không có căn cứ chuyển số này sang RF hoặc coi 10 ms là độ trễ inference từng mẫu. Không tái lập thí nghiệm kênh vật lý.
- [Đối chứng định tính cũ](../results/sota_literature_2022_2026.csv) gồm ET-BERT học biểu diễn byte mã hóa, YaTC dùng biểu diễn dạng ảnh và Transformer, NetMamba dùng kiến trúc trạng thái Mamba. Cả ba ghi Not Reproduced vì biểu diễn đầu vào và cơ chế tiền huấn luyện khác bản tổng hợp theo giây.

[Phân loại nguồn số liệu](sota_comparison.csv) tách published, reproduced internal baseline và internal. Không có giá trị ước lượng từ hình. Dữ liệu, nhãn, thời gian quan sát, giao thức và phần cứng khác nhau nên không xếp hạng chung hoặc tuyên bố vượt SOTA.
