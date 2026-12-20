# Phase 03 · Định nghĩa tín hiệu

Nguồn là bản chụp chỉ đọc của bảng Doris traffic_event_fact. Mỗi hàng là một sự kiện đã tổng hợp, có thể có nhiều dòng cùng giây. Không có payload, thứ tự packet, kích thước packet hoặc nhãn thời gian phát video để suy ra QoE. Nhãn từ service_type và service_category được kiểm tra một giá trị duy nhất cho mỗi phiên. Không giả định RTT của YouTube luôn cao.

## Từ phiên đến cửa sổ

1. Chia theo file và nhóm liên quan trước khi tổng hợp. Dùng mốc thời gian trong Doris như đã lưu, không suy đoán múi giờ thực của người dùng. Mỗi giây có dữ liệu, băng thông = 8 × tổng traffic_bytes / 1.000.000 Mbps. RTT mỗi giây là trung bình latency_ms hợp lệ tại giây đó. Mỗi giây quan sát có trọng số bằng nhau khi tính đặc trưng cửa sổ.
2. Bắt đầu tại floor(epoch_seconds/W) × W và xét các khoảng [start, start+W) không giao nhau trong một phiên. Từ khoảng chứa giây đầu đến khoảng chứa giây cuối, tính cả khoảng rỗng và hai biên. Nếu W lần lượt là 5/10/15/30/60 giây thì giữ khi có tối thiểu 2/4/5/10/20 giây được quan sát. Không nhập dữ liệu từ phiên khác.
3. Giây thiếu là NaN. Mẫu số coverage cửa sổ là toàn bộ khoảng ứng viên. Mẫu số coverage tín hiệu là số giây thực sự có dữ liệu. Báo thêm phần ngoài biên phiên trong số ô trống. Không coi khoảng trống là 0 Mbps. Không nội suy RTT. Cửa sổ chỉ có thể chốt khi hết W giây theo đồng hồ dữ liệu, chưa tính trễ đến.
4. Đặc trưng bị thiếu vì không có hai giây liên tiếp được điền bằng trung vị của tập huấn luyện trong fold. Tất cả phép tính còn lại là cục bộ trong chính cửa sổ. Không dùng dữ liệu tương lai ngoài thời điểm kết thúc cửa sổ. Phân vị nội suy tuyến tính, độ lệch chuẩn tổng thể ddof=0.

## Đặc trưng

| Khối | Nội dung | Cách hiểu |
|---|---|---|
| A · 5 biến | mean, std, max, p95, burst_ratio | 4 thống kê Mbps trên giây quan sát, burst_ratio = max/mean, trả 0 khi mẫu số 0 |
| B · 9 biến | median, min, p10, p25, p75, p90, IQR, CV, observed_zero_ratio | IQR = p75 − p25, CV = std/mean (0 nếu mean = 0), tỷ lệ 0 chỉ trên giây đã ghi nhận |
| C · 7 biến | mean, median, std, min, max, p95 và số giây có RTT | Đơn vị ms ngoại trừ số giây. Số giây hợp lệ cũng tiết lộ độ dày tín hiệu. Dùng C_signal bỏ biến đếm để kiểm soát |
| D · 10 biến | Trung bình và p95 trị tuyệt đối sai phân, std sai phân có dấu, burst_fraction, active_fraction, adjacent_fraction, max_gap_seconds, max_active_run_seconds, switch_fraction và trung bình trị tuyệt đối sai phân RTT | Chỉ tính sai phân trên cặp giây liền kề đều quan sát được. Không có cặp thì trả NaN cho thống kê sai phân và tỷ lệ chuyển trạng thái |

Burst là giây có Mbps lớn hơn hai lần median tại cửa sổ. Burst_fraction dùng số giây quan sát làm mẫu số. Active_fraction bằng số giây có lượng byte dương chia W. Adjacent_fraction dùng W−1 làm mẫu số. Max_gap đếm dãy ô thiếu dài nhất, có thể gồm biên. Max_active_run đếm dãy ô dương dài nhất. Switch_fraction là tỷ lệ thay đổi trạng thái burst trên cặp hợp lệ. Các chỉ số thiếu và hoạt động có thể phản ánh cách thu hơn là chính ứng dụng.

[Danh mục và đơn vị](../results/feature_inventory.csv) · [Bộ biến được phép](../configs/feature_sets.json) · [Mã tính](../scripts/signals.py). A, AB, C, ABC, ABCD là năm phương án chính. ABD loại mọi biến RTT, kể cả sai phân RTT. C_signal chỉ giữ sáu thống kê RTT. Không đưa ID, thời gian tuyệt đối, thông tin môi trường hoặc tên dịch vụ vào vector.
