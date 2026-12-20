# Phase 07 · Nhật ký tìm kiếm

**PARTIAL · Tạm hoãn so sánh theo yêu cầu.** Trước khi thay đổi phạm vi, đã tìm các bài giai đoạn 2022–2026 về nhận dạng ứng dụng, ưu tiên lưu lượng di động, chuỗi byte theo giây, độ trễ và cách chia theo phiên. Các bài cần payload, chuỗi gói có hướng hoặc dữ liệu người dùng không sẵn trong bảng fact sẽ cần thiết kế khác. Từ khóa và ghi chú ban đầu chỉ phục vụ sàng lọc.

Đã thực hiện 35 truy vấn theo 14 lượt. Dịch vụ đăng ký DOI xác nhận 7/10 bản ghi siêu dữ liệu. Những lần không truy cập được không chứng minh bài báo không tồn tại. [Nhật ký gốc](../configs/literature_queries.json), [trạng thái cuối và lượt bổ sung](../results/literature_scope.json), [phản hồi đăng ký đã rút gọn](../results/doi_metadata.json).

Chưa chạy phương pháp của bài báo nào, chưa lập bảng đối chiếu với công bố và không đưa ra kết luận SOTA. Không chấm thêm tập kiểm tra, không thay đổi quyết định chọn mô hình. Giai đoạn này độc lập với kết quả nội bộ của Phase 01–06.

## Truy vấn đã thực hiện theo UTC

### q1 · 2026-12-20 13:21:36 UTC

- "GAViST5G" application traffic classification random forest gaming video streaming 5G machine learning classification
- "GAViST5G" traffic classification site:arxiv.org OR site:ieeexplore.ieee.org OR site:link.springer.com OR site:sciencedirect.com

### q2 · 2026-12-20 13:21:46 UTC

- site:arxiv.org "traffic classification" "random forest" number of trees statistical features encrypted traffic classification flow 2023 OR 2024 OR 2025
- site:arxiv.org "5G" application traffic classification machine learning statistical features prediction time 2024 OR 2025 OR 2026

### q3 · 2026-12-20 13:21:53 UTC

- encrypted traffic classification application classification flows "n_estimators" "max_depth" random forest XGBoost traffic classification classification results 2024 2025 site:link.springer.com OR site:mdpi.com OR site:arxiv.org
- "encrypted traffic classification" lightweight application traffic classification inference time per flow random forest early 2022 2023 QUIC site:dl.acm.org OR site:arxiv.org OR site:sciencedirect.com

### q4 · 2026-12-20 13:21:59 UTC

- "traffic classification" "2026" 5G encrypted flow classification macro F1 latency real time QUIC application site:arxiv.org OR site:ieeexplore.ieee.org OR site:link.springer.com OR site:sciencedirect.com
- "2026" "encrypted traffic classification"  inference time lightweight encrypted network traffic classification 2026 same dataset random forest macro F1

### q5 · 2026-12-20 13:22:54 UTC

- site:arxiv.org "encrypted traffic classification" "n_estimators" random forest internet traffic mobile application flows
- site:arxiv.org "traffic classification" "trees" Random Forest lightweight flow features number of trees traffic applications VPN 2022 2023 2024
- site:arxiv.org "Fast and lean encrypted internet traffic classification"

### q6 · 2026-12-20 13:23:09 UTC

- "traffic classification" "MiniRocket" network traffic classification flow rate time series aggregate bandwidth traffic application 2023 2024 2025
- "application" "traffic classification" "time series" statistical features bandwidth per second video streaming encrypted window based random forest mobile traffic 2022..2026
- "5G traffic" machine learning service classification dataset time series bandwidth throughput features random forest games 5G dataset gaming 2025 paper

### q7 · 2026-12-20 13:23:22 UTC

- "Video Stream Recognition Using Bitstream Shape" site:pmc.ncbi.nlm.nih.gov OR site:pubmed.ncbi.nlm.nih.gov
- "Real-time Traffic Classification for 5G NSA Encrypted" DOI Fei IEEE
- "MEGATRON: Machine Learning in 5G with Analysis" DOI IEEE ICC

### q8 · 2026-12-20 13:24:07 UTC

- "traffic classification" "time series" "throughput" 5G downlink app classification 1D CNN k-nearest neighbors streaming based throughput traffic classification filetype:pdf 2022..2026
- "Encrypted traffic classification" "ROCKET" time series classification Minirocket 2024 5G internet traffic application filetype:pdf
- application "bitstream" traffic shape 2022 Darius application recognition algorithms filetype:pdf

### q9 · 2026-12-20 13:24:13 UTC

- "When Simple Model Just Works" classification traffic features PDF
- "traffic classification" "CESNET-QUIC22" "Random Forest" trees features setup sklearn 2023 2024 filetype:pdf
- traffic classification "5G" application recognition traffic features averaging random forest "100 trees" filetype:pdf 2022..2026

### q10 · 2026-12-20 13:24:53 UTC

- "Encrypted traffic classification: the QUIC case" "10.23919" TMA 2023
- "MEGATRON" Belgiovine "10.1109/ICNC" 2024
- "When Simple Model Just Works" "10." Jerabek network traffic classification DOI 2025 2026

### q11 · 2026-12-20 13:25:00 UTC

- "MEGATRON: Machine Learning in 5G with Analysis of Traffic in Open Radio Access Networks" "DOI" IEEE 2024 Belgiovine

### q12 · 2026-12-20 13:25:02 UTC

- "ET-BERT: A Contextualized Datagram" 2022 10.1145 ACM
- "When Simple Model Just Works" network traffic classification IEEE 2025 2026 conference TMA DOI arxiv

### q13 · 2026-12-20 13:31:17 UTC

- "GAViST5G" -Descriptor -Kaggle traffic classification AI 2026 accuracy model results
- "GAViST5G" 5G traffic application classification encrypted gaming 2026 accuracy Random Forest -Descriptor
- "gaming and video streaming traffic for 5G" traffic classification model accuracy XGBoost 2026 AI -Descriptor

### q14 · 2026-12-20 13:33:12 UTC

- "Video Stream Recognition Using Bitstream Shape" Github code data availability model CNN Paulikas Chmieliauskas 60 seconds github.com
- "Video Stream Recognition Using Bitstream Shape for Mobile Network QoE" "conv1d" filters 60 sensors-23-02548-g005 pdf
- "Video Stream Recognition Using Bitstream Shape for Mobile Network QoE" filetype:pdf -site:nih.gov


## Tái lập Phase 07

Tổng hợp ngoại tuyến từ các tệp đã lưu. Script 07_metadata.py đã dùng để đọc metadata công khai trước khi tạm hoãn. Không cần mạng để kiểm tra nhật ký. Không huấn luyện ở bước này.

Seed gốc 42. Chạy tuần tự, giới hạn 1 luồng tính toán trên AMD Ryzen 7 5700U with Radeon Graphics (15.34 GiB RAM), Python 3.12.10. Phiên bản đầy đủ trong [reproducibility.json](../results/reproducibility.json) và [tệp khóa](../configs/requirements.lock). Lệnh từ thư mục gốc, dùng môi trường riêng.

~~~powershell
.\experiments\.venv\Scripts\python.exe -B -u experiments/scripts/07_literature.py
~~~
