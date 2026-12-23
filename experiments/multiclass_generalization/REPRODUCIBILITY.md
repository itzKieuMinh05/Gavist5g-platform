# Tái lập trên Windows

Dùng bản sao riêng của repo ở a5fe906 có thư mục nghiên cứu này, đúng 122 CSV dưới data theo session_id của manifest gốc và bản gzip trong experiments. Chạy từ experiments/multiclass_generalization, dùng Python 3.12.10 trong môi trường riêng. Để bảo toàn kết quả, chạy trong bản sao trống đầu ra. Các lệnh sẽ ghi lại tệp cùng tên trong thư mục nghiên cứu. Không dùng pickle hoặc mã nguồn từ nguồn không tin cậy.

```powershell
$py = "../../.venv/Scripts/python.exe"
& $py -m pip install -r requirements.txt
& $py audit.py
& $py trajectory.py
& $py controls.py
& $py cv.py
& $py deep.py
& $py final_eval.py
& $py deep.py test
& $py benchmark.py
& $py deep_benchmark.py
& $py report.py
& $py verify.py
```

Kiểm tra mã thoát từng lệnh. Các lượt controls, cv và deep trên development độc lập sau khi khóa. Một số lượt đã chạy đồng thời, thời gian huấn luyện có thể phụ thuộc tải. Benchmark suy luận chạy riêng. Máy nghiên cứu dùng thêm _deps cục bộ cho CatBoost và PyTorch CPU. Pickle và trọng số cục bộ không cần cho bước audit, được tái tạo bởi các script. Dữ liệu cũ, pipeline production và Docker không được ghi. Thay đổi phiên bản thư viện, số luồng, thuật toán số hoặc CPU có thể làm thay đổi điểm số và đặc biệt là thời gian. Không dùng seed để nhắm một mức accuracy.
