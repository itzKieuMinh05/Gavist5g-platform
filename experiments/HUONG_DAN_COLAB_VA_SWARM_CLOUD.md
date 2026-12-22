# Hướng dẫn chạy thực nghiệm 8 lớp + SOTA (Colab) & Docker Swarm Cloud FREE (0 đồng, không cần Azure)

Tài liệu này gom gọn đúng 2 phần để bro hoàn thành **đủ số liệu, biểu đồ và bằng chứng triển khai** trong vòng 1 ngày để cập nhật report gửi thầy Nguyễn Quang Hùng.

---

## Phần 1 · Train mô hình 8 lớp (`7 ứng dụng + Unknown`) & So sánh SOTA trên Google Colab (FREE GPU T4, ~5–8 phút)

### Các file cần chuẩn bị (đã tạo sẵn trong `d:\BTL\Bigdata\experiments\`)
1. `gavist5g_per_second_914k.csv.gz` — Toàn bộ **913.987 dòng / 122 phiên / 7 ứng dụng** đã nén gọn chỉ **~7,93 MB**.
2. `GAViST5G_8Class_SOTA_Colab.ipynb` — Notebook hoàn chỉnh chạy sẵn tất cả thí nghiệm.

### 4 bước chạy trên Google Colab
1. Mở [https://colab.research.google.com](https://colab.research.google.com) → chọn **Upload** → tải file **`GAViST5G_8Class_SOTA_Colab.ipynb`** lên.
2. Đổi Runtime sang GPU miễn phí: menu **Runtime → Change runtime type → Hardware accelerator: T4 GPU → Save**.
3. Bấm menu **Runtime → Run all**:
   - Ở Cell 2 sẽ hiện nút **Choose Files** → chọn file **`gavist5g_per_second_914k.csv.gz`** (~7,93 MB, tải lên chỉ mất ~3 giây).
   - Chờ **~5–8 phút** để Colab chạy tự động toàn bộ:
     - **Thí nghiệm 1:** Khảo sát cửa sổ **`5s, 10s, 15s, 30s, 60s` (1 phút)** trên cả bài toán **7 ứng dụng** và **3 nhóm QoS**.
     - **Thí nghiệm 2:** So sánh **SOTA (2022–2026)** gồm `Hybrid HDBSCAN + RF`, `Hybrid HDBSCAN + LightGBM`, `Random Forest`, `XGBoost`, `LightGBM`, `CatBoost`, `1D-CNN`, `BiLSTM`, `Temporal Transformer` về **Accuracy, Macro-F1, Train Time, Inference Latency (ms/window), Model Size (MB)** (kèm bảng đối chiếu tài liệu `ET-BERT`, `YaTC`, `NetMamba`, `GAViST5G`).
     - **Thí nghiệm 3:** Đánh giá **Lớp thứ 8 (`Unknown`) Open-Set** (giấu hẳn `Crave` và `VAL` khỏi tập Train rồi thả vào Test) so với `RF + Softmax Threshold` và `Isolation Forest + RF`.
     - **Thí nghiệm 4:** Tự động vẽ 5 biểu đồ **300 DPI** và đóng gói tất cả thành **`gavist5g_8class_sota_results.zip`** tự tải về máy bro!
4. Giải nén `gavist5g_8class_sota_results.zip` vào `d:\BTL\Bigdata\experiments\results\` để chèn thẳng biểu đồ + bảng số liệu vào báo cáo LaTeX / Slide.

---

## Phần 2 · Triển khai Docker Swarm 3 node trên Cloud FREE (Không cần Azure, không cần thẻ Visa!)

### Cách nhanh nhất: **Play with Docker** (`https://labs.play-with-docker.com/`)
Play with Docker cấp miễn phí cụm Linux đa node thật trên Cloud (tối đa 5 node, phiên 4 tiếng, chỉ cần đăng nhập **tài khoản Docker Hub** miễn phí).

#### Bước 1: Tạo cụm 3 node Swarm (30 giây)
1. Vào [https://labs.play-with-docker.com/](https://labs.play-with-docker.com/) → đăng nhập Docker Hub → bấm **Start**.
2. Bấm **+ ADD NEW INSTANCE** đúng **3 lần** để có `node1`, `node2`, `node3`.
3. Trên **`node1`** (chọn làm Manager), chạy:
   ```bash
   docker swarm init --advertise-addr $(hostname -i)
   ```
   Copy dòng lệnh `docker swarm join --token SWMTKN-...` mà terminal in ra.
4. Dán dòng `docker swarm join ...` đó vào **`node2`** và **`node3`**.
5. Quay lại **`node1`**, kiểm tra đủ 3 node:
   ```bash
   docker node ls
   ```
   *(Chụp ảnh màn hình #1: thấy 1 Leader + 2 Worker đều `Ready / Active`!)*

#### Bước 2: Deploy Stack Lambda lên cụm 3 node
1. Trên **`node1`**, tải hoặc tạo file `docker-stack-pwd.yml`:
   - Cách dễ nhất: chạy `cat <<'EOF' > docker-stack-pwd.yml`, dán toàn bộ nội dung file `d:\BTL\Bigdata\docker-stack-pwd.yml`, gõ `EOF` rồi Enter.
2. Triển khai Stack:
   ```bash
   docker stack deploy -c docker-stack-pwd.yml gavist5g
   ```
3. Kiểm tra dịch vụ đang chạy rải trên 3 node (chờ ~30–60 giây để pull image):
   ```bash
   docker service ls
   docker stack ps gavist5g
   ```
   *(Chụp ảnh màn hình #2: thấy `gavist5g_spark-worker` 2/2 replicas chạy phân tán trên các node + Kafka, RustFS, Postgres, Grafana, Prometheus!)*

#### Bước 3: Thử nghiệm Scale & Fault Tolerance (ăn điểm báo cáo!)
1. **Scale ngang Spark Worker `2 → 3`:**
   ```bash
   docker service scale gavist5g_spark-worker=3
   docker service ps gavist5g_spark-worker
   ```
2. **Thử nghiệm chịu lỗi (tắt/drain `node3`):**
   ```bash
   docker node update --availability drain node3
   docker service ps gavist5g_spark-worker
   ```
   → Docker Swarm tự động dời task của `spark-worker` từ `node3` sang `node1`/`node2` mà dịch vụ không gián đoạn! *(Chụp ảnh màn hình #3!)*

---

## Phần 3 · Phương án Cloud VM chạy full `docker-stack.yml` (nếu có thêm thời gian sau báo cáo)

| Phương án | Chi phí / Thẻ | Cấu hình | Phù hợp |
|---|---|---|---|
| **Play with Docker** (`labs.play-with-docker.com`) | 0đ, **không cần thẻ Visa** | Tối đa 5 node (phiên 4 giờ) | Demo/chụp bằng chứng **Docker Swarm 3 node Cloud** ngay trong 1 ngày |
| **Oracle Cloud Always Free** | 0đ vĩnh viễn (cần thẻ debit xác minh) | 4 OCPU ARM + **24 GB RAM** | Chạy full `docker-stack.yml` (Doris + Superset + Spark + Kafka) |
| **GCP Free Trial** | `$300` / 90 ngày (cần thẻ xác minh) | Tùy chọn 2–3 VM Ubuntu | Thử nghiệm benchmark phân tán nhiều node dài ngày |
| **2 laptop nhóm chung Wi-Fi/LAN** | 0đ, **không cần thẻ** | Tổng RAM 2 máy (vd 8 + 16 GB) | Dùng script `.\scripts\deploy_swarm.ps1` chạy Swarm local đa máy thật |

### Lệnh chạy nhanh Swarm trên máy local (Windows PowerShell)
```powershell
# Khởi tạo Swarm & deploy stack đầy đủ:
.\scripts\deploy_swarm.ps1 -Mode local -ScaleWorkers 2

# Hoặc chạy thử stack public image nhẹ:
.\scripts\deploy_swarm.ps1 -Mode pwd -ScaleWorkers 2

# Gỡ stack khi xong:
.\scripts\deploy_swarm.ps1 -TearDown
```
