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

> **Lưu ý (2026):** `labs.play-with-docker.com` đã ngừng hoạt động. Nhóm đã chuyển sang và kiểm chứng thực tế trên **iximiuz Labs** (miễn phí 1 giờ/ngày, không cần thẻ Visa, dựng sẵn cụm 3 máy ảo Linux chạy Docker Swarm).

### Nền tảng đã kiểm chứng: **iximiuz Labs** (`https://labs.iximiuz.com/playgrounds/docker-swarm`)
iximiuz Labs cấp sẵn cụm **3 máy ảo Cloud Linux thật** nối sẵn **Docker Swarm** (`manager` Leader, `worker-01`, `worker-02`, **Docker Engine `29.10.1`**) kèm tính năng **Expose Port** tạo URL công khai HTTPS (`*.iximiuz.com`).

#### Bước 1: Mở cụm 3 node Swarm (20 giây)
1. Vào [https://labs.iximiuz.com/playgrounds/docker-swarm](https://labs.iximiuz.com/playgrounds/docker-swarm) → đăng nhập miễn phí bằng **Google** hoặc **GitHub** → bấm **Start**.
2. Vào tab **`manager`**, kiểm tra đủ 3 node đã nối sẵn:
   ```bash
   docker node ls
   ```
   *(Thấy `manager` Leader, `worker-01`, `worker-02` đều `Ready / Active`, Docker Engine `29.10.1`.)*

#### Bước 2: Deploy Stack Lambda lên cụm 3 node
1. Trên **`manager`**, tạo file `docker-stack-pwd.yml`:
   - Chạy `cat <<'EOF' > docker-stack-pwd.yml`, dán toàn bộ nội dung file `d:\BTL\Bigdata\docker-stack-pwd.yml`, gõ `EOF` rồi Enter.
2. Triển khai Stack:
   ```bash
   docker stack deploy -c docker-stack-pwd.yml gavist5g
   ```
3. Kiểm tra dịch vụ đang chạy rải trên 3 node (chờ ~45–60 giây để pull image):
   ```bash
   docker service ls
   docker stack ps gavist5g --filter "desired-state=running"
   ```
   *(Cả 7/7 dịch vụ lên `1/1`, `gavist5g_spark-worker` `2/2` phân bổ đều trên `manager`, `worker-01`, `worker-02`.)*

#### Bước 3: Thử nghiệm Scale & Fault Tolerance (đã kiểm chứng thực tế!)
1. **Scale ngang Spark Worker `2 → 3`:**
   ```bash
   docker service scale gavist5g_spark-worker=3
   docker service ps gavist5g_spark-worker --filter "desired-state=running"
   ```
2. **Thử nghiệm chịu lỗi (tắt/drain `worker-02`):**
   ```bash
   docker node update --availability drain worker-02
   sleep 10
   docker node ls
   docker service ps gavist5g_spark-worker
   ```
   → Task `spark-worker.1` trên `worker-02` chuyển `Shutdown` (`10.0.1.16 DEAD`) và Docker Swarm **tự động khởi tạo bản sao thay thế trên `manager`** trong ~5 giây, giữ nguyên `3/3` (`Alive Workers: 3`).

#### Bước 4: Mở giao diện Web online qua HTTPS (Port Publishing)
Ở góc trên phải `iximiuz Labs`, bấm **Expose Port** → chọn máy **`manager`** (HTTP) và thêm các cổng:
- **`8088`** → **Apache Spark Master Web UI** (`Alive Workers: 3`, `6 Cores`, `2.3 GiB RAM`)
- **`3000`** → **Grafana Dashboard** (`admin` / `admin123`) — thêm Data Source Prometheus với URL DNS nội bộ **`http://prometheus:9090`**
- **`9001`** → **RustFS S3 Console** (`rustfsadmin` / `rustfsadmin123`) — tạo thùng chứa `gavist5g`
- **`9090`** → **Prometheus UI**

---

## Phần 3 · Phương án Cloud VM chạy full `docker-stack.yml` (nếu có thêm thời gian sau báo cáo)

| Phương án | Chi phí / Thẻ | Cấu hình | Phù hợp |
|---|---|---|---|
| **iximiuz Labs** (`labs.iximiuz.com/playgrounds/docker-swarm`) | 0đ, **không cần thẻ Visa** | 3 máy ảo Cloud Linux (1 giờ/ngày miễn phí) | Demo/quay video/chụp bằng chứng **Docker Swarm 3 node Cloud** |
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
