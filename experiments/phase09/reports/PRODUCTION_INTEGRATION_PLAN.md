# Đề xuất sau khi được duyệt

1. Xác nhận nhãn của các tệp chồng lấn và thu đợt độc lập, ưu tiên ứng dụng streaming thưa. Khóa trước yêu cầu về F1 từng lớp, coverage, yield và chi phí. Thiết lập định danh phiên phục vụ độc lập với tên ứng dụng.
2. Đối chiếu hash trong configs/candidate_lock.json, phiên bản bộ học, danh sách biến và cách xử lý giây thiếu. Kiểm thử phát lại trên một bản sao chỉ đọc của fact. Dùng tín hiệu có sẵn tại thời điểm quyết định cho nhánh trực tuyến.
3. Trình kết quả cùng độ phủ và số nhóm trên dashboard thử nghiệm sau phê duyệt. Khóa logic gồm phiên bản model, feature schema, task, cửa sổ, run và phiên. Phân biệt rỗng, thiếu quan sát, từ chối tự tin và thiếu nhãn đánh giá.
4. Nếu được duyệt chạy song song thì ghi riêng vùng kết quả versioned, so khớp dự đoán, tài nguyên và trễ thực tế trước khi đổi nguồn đọc. Giữ con trỏ phiên bản cũ để phục hồi. Deployment cần quyết định riêng của chủ dự án. [Hợp đồng Doris trước đây](../../reports/integration_plan.md).

