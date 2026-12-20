# Phase 02 · Giao thức đánh giá đã đăng ký trước khi chọn mô hình

**PASS**. [Khóa chia mẫu](../configs/split_lock.json) và [manifest](../results/split_manifest.csv) được lập từ thông tin phiên của Doris trước khi tạo cửa sổ nghiên cứu. Phase 01 là kiểm toán độc lập của công thức cũ trên cùng kho dữ liệu. Test mới là holdout theo nhóm trong kho này. Để có kiểm chứng bên ngoài vẫn cần một đợt thu mới.

## Đơn vị và phạm vi

- Nguồn duy nhất để học là snapshot SELECT ở Phase 01. Session là tiền tố event_id trước hậu tố số thứ tự. Phân loại trực tiếp Gaming/Streaming, hoặc Crave, LOL, Netflix, PrimeVideo, TFT, VAL, YouTube. Phân cấp chạy category rồi chọn một mô hình con. Sai ở tầng một không được sửa bằng nhãn thật khi suy luận.
- Tạo nhóm liên thông cho các file có khoảng thời gian giao nhau hoặc cùng trò chơi Global, chỉ số trận và ngày đo. Chuỗi giờ địa phương có thể khác múi giờ. Quy tắc này thận trọng, có thể ghép dư. Loại khỏi thí nghiệm chính file lớn chứa toàn bộ tín hiệu của file nhãn khác. Không đổi nhãn, không suy diễn danh tính. Chạy độ nhạy loại cả hai phía trên development.
- Dùng StratifiedGroupKFold trên một hàng mỗi phiên. Lấy fold 0 của phép chia 5 phần làm test. Dùng bốn fold trên development, trong mỗi fold huấn luyện dùng ba fold con để chọn siêu tham số. [Danh sách fold con](../results/inner_folds.csv). Chọn cấu hình chia trong 64 seed liên tiếp theo số nhóm tối thiểu và độ cân bằng số phiên theo lớp, không theo đặc trưng, kích thước cửa sổ hoặc hiệu năng. Seed gốc 42, seed chia 45, CV 1061, fold con 2055/2184/2287/2367.
- Chỉ kiểm tra tính toàn vẹn, số lượng và trùng lặp trên test trước khi khóa mô hình. Không dùng thống kê phân bố test để chọn đặc trưng, lớp, siêu tham số hay mô hình. Dành Phase 05 cho một lần tính dự đoán test của các phương án đã khóa. Phase 06 chỉ bấm giờ và so khớp checksum dự đoán, không lựa chọn lại. Phương pháp từ tài liệu bổ sung ở Phase 07 chỉ được đánh giá bằng cùng CV development, trừ khi đã có dự đoán khóa từ Phase 05. Không tái sử dụng test cho tìm kiếm.

## Quy tắc học

- Cửa sổ đồng hồ không trượt 5, 10, 15, 30 và 60 giây trong từng phiên. Giữ khi có ít nhất max(2, ceil(W/3)) giây có dữ liệu, bao gồm cửa sổ biên đạt điều kiện. Không coi giây thiếu là giây 0. Biến đầu vào chỉ gồm các thống kê của lưu lượng và RTT đã nêu trong feature_spec. Cấm thời gian tuyệt đối, đường dẫn, định danh, tên ứng dụng, category, tọa độ, quốc gia, operator, scope, connection, giao thức và Kafka. Chỉ cho phép metadata ở thí nghiệm phát hiện shortcut riêng.
- Imputation trung vị, chuẩn hóa, học cụm, purity, trọng số lớp nếu dùng và mọi chọn lựa theo dữ liệu chỉ được fit ở train của fold. Không chọn biến bằng toàn bộ dữ liệu, không nhân bản mẫu. Mô hình cụm dùng approximate_predict trên phần chưa thấy. Hybrid dự phòng bằng RF với mọi mẫu còn lại. Chế độ chỉ dùng cụm có thể từ chối, báo coverage và Macro F1 có điều kiện riêng. Không gán noise thành sự cố.
- Họ mô hình được so sánh trên cùng cửa sổ 30 s và đặc trưng kết hợp bằng nested CV. Xếp hạng bằng trung bình Macro F1 validation không trọng số giữa các fold. Một lưới nhỏ được ấn định trước từng lượt chạy. Các ablation dùng cấu hình cố định, cùng nhóm, báo cả số phiên chung và coverage. Khảo sát đồng thời nhiều phương án có thể làm điểm CV tốt nhất lạc quan.
- Ưu tiên phương án có đủ lớp trong mọi fold, xét Macro F1 trên các phiên chung, độ phủ các phiên và thời gian quan sát. Chấp nhận kém tối đa 0,01 Macro F1 trong nhóm dẫn đầu để ưu tiên cửa sổ ngắn hơn và chi phí dự đoán thấp hơn. Chỉ so các phương án trả nhãn mọi mẫu. Báo riêng coverage cửa sổ trước khi học. Chốt cấu hình và hash trước lần đo test.
- Kiểm chứng bằng xáo nhãn theo bó nhóm cùng số phiên. Giữ nguyên các cửa sổ thuộc mỗi phiên và dùng nhãn nhị phân suy từ ứng dụng đã xáo. Đây là đối chứng âm mô tả, có nhóm ít hoán đổi được. Thử domain mới trên development, loại mọi nhóm liên quan khỏi train, chỉ so ứng dụng có mặt ở cả hai miền, ít nhất hai nhãn cho từng tác vụ.

## Chỉ số và tính bất định

Accuracy và Macro F1 theo cửa sổ trên tập nhãn cố định. Ghi cả balanced accuracy, weighted F1, per-class, ma trận, trung bình theo phiên và coverage khi đánh giá cuối. Phân biệt giá trị gộp dự đoán ngoài fold và trung bình bốn fold. Theo dõi train trừ validation. Không dùng số cửa sổ làm số phép thử độc lập.

Lấy mẫu hoàn lại 2.000 lần theo nhóm thu, giữ nguyên mọi phiên và cửa sổ trong nhóm. Dùng phân vị 2,5% và 97,5%. Accuracy dùng mọi lần, Macro F1 chỉ dùng các lần đủ nhãn, báo số lần hợp lệ. Đây là khoảng mô tả có điều kiện trên mô hình đã fit, không đo biến động huấn luyện. PrimeVideo có một nhóm test nên không ước lượng được biến thiên giữa các phiên của riêng lớp này. Hệ thống không có định danh người dùng hay xác nhận trận đấu từ đơn vị thu.
