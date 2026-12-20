from common import *
from sklearn.metrics import f1_score
def main():
    archive=read(ARCHIVE)
    history=archive["ml_benchmark"]
    inv=pd.read_csv(RESULTS/"dataset_inventory.csv")
    metrics=pd.read_csv(RESULTS/"original_baseline.csv")
    cm=pd.read_csv(RESULTS/"original_confusion.csv")
    legacy=pd.read_parquet(DATA/"legacy_doris_30s.parquet")
    pr=pd.read_parquet(DATA/"legacy_predictions.parquet")
    cfg=read(CFG/"legacy_splits_and_rules.json")
    source=read(DATA/"doris_snapshot.json")
    rep=read(RESULTS/"reproducibility.json")
    assert set(cfg["production"]["test_session_ids"])==set(cfg["benchmark"]["test_session_ids"])
    ordered=["Gaming_as_Gaming","Gaming_as_Streaming","Streaming_as_Gaming","Streaming_as_Streaming"]
    hist=[]
    for model,b in history["models"].items():
        a,c,d,e=[b["confusion_matrix"][k] for k in ordered]
        accuracy=(a+e)/history["test_windows"]
        f1=.5*(2*a/(2*a+c+d)+2*e/(2*e+c+d))
        assert a+c+d+e==history["test_windows"] and round(accuracy,6)==b["accuracy"] and round(f1,6)==b["macro_f1"]
        hist.append(dict(source="archived_only",model=model,windows=history["test_windows"],
             correct=a+e,accuracy=accuracy,macro_f1=f1,**b["confusion_matrix"]))
    csv("archived_baseline_check.csv",hist)
    for row in metrics.itertuples():
        pred=pr[(pr.variant==row.variant)&(pr.split==row.split)]
        assert len(pred)==row.windows
        assert (pred.label_name==pred[row.model.lower()]).sum()==row.correct
        assert np.isclose(row.macro_f1,f1_score(pred.label_name,pred[row.model.lower()],labels=BINARY,average="macro"))
    comparison=metrics.drop(columns=["cohort"])
    stat=inv.groupby("application").agg(files=("session_id","size"),events=("events","sum"),windows=("windows_30s","sum"),
           global_files=("scope",lambda s:(s=="Global").sum()),local_files=("scope",lambda s:(s=="Local").sum())).reset_index()
    csv("source_session_counts.csv",stat)
    recovery=pd.read_csv(RESULTS/"archive_recovery_checks.csv")
    test=metrics[(metrics.variant=="benchmark") & (metrics.split=="test")].set_index("model")
    s=test.loc["RF"]; h=test.loc["Hybrid"]
    checks=cm.groupby(["variant","model","split"]).windows.sum().sort_index().equals(
            metrics.set_index(["variant","model","split"]).windows.sort_index())
    assert checks
    note=f"""# Phase 01 · Kiểm tra mô hình gốc và tái lập trên Doris

**PARTIAL** — Tái lập được mức làm tròn 99,91% cho RF trên bản chụp hiện tại. Hybrid có kết quả khác. Thiếu bản chụp sự kiện và danh sách phiên của lần đo cũ nên chưa thể tái lập chính xác cohort cũ.

## Hai lần đo có mẫu số khác nhau

Ngày 03/12/2026, [JSON benchmark gốc](../../benchmark/results/cold_path_20261203_081008.json) ghi 228.101 sự kiện, 53 phiên, 5.081 cửa sổ (3.967 train, 1.114 test, 11 phiên test). Cả hai mô hình đều đúng 1.113/1.114. Ma trận theo thứ tự Gaming, Streaming là [[628, 0], [1, 485]]. Tính lại được accuracy {hist[0]['accuracy']:.6%}, Macro F1 {hist[0]['macro_f1']:.6f}. Đây là phép kiểm tra số học độc lập. Bảy Unknown của Hybrid trong archive thuộc toàn tập, không thuộc test.

Ngày chạy nghiên cứu, truy vấn chỉ đọc trên **gavist5g_warehouse.traffic_event_fact** trả về {inv.events.sum():,} sự kiện, {int(inv.traffic_bytes.sum()):,} byte và {len(inv)} tên file. Thời gian từ {inv.first_time.min()} đến {inv.last_time.max()}. Không có bản ghi lịch sử trong ai_model_metrics hay ai_predictions tại lúc chụp. Không tìm thấy model nhị phân lưu sẵn trong repository trước nghiên cứu. Mã cũ huấn luyện lại trong bộ nhớ. Không gọi quy trình ghi bảng hoặc thay đổi state.

{table(stat)}

Tổng cộng {len(legacy):,} cửa sổ. Số phiên ở đây là số tên file phân biệt. Quan hệ cùng lượt thu dù khác file được kiểm tra ở Phase 02. Cơ chế nguồn của [producer](../../ingestion/producer.py) dùng đường dẫn và số thứ tự làm event_id. Dữ liệu dùng để tính đặc trưng, nhãn và huấn luyện đều từ Doris. Đối chiếu checksum từng CSV và thứ tự cột Time, Length, ARTT với Doris cho {inv.source_rows_equal_time_length_artt.sum()}/{len(inv)} file trùng khớp. Bản chụp tách event_id tại dấu hai chấm cuối thành session_id và seq. Dấu vân tay trước và sau truy vấn trùng nhau, bao gồm số ID phân biệt, tổng byte, tổng RTT và biên thời gian. Xem [metadata và schema](../data/doris_snapshot.json) và [inventory theo nguồn](../results/dataset_inventory.csv). Trường org có cả nhà cung cấp nội dung và mạng truy cập. Tổ chức không có tiền tố AS và khác Unknown duy nhất của mỗi file được dùng làm chỉ dấu mạng truy cập, kèm quốc gia của các dòng đó.

## Kết quả chạy lại

{table(comparison,6)}

RF đúng {int(s.correct):,}/{int(s.windows):,} ({s.accuracy:.4%}). Hybrid đúng {int(h.correct):,}/{int(h.windows):,} ({h.accuracy:.4%}) khi tính mọi lần từ chối là chưa phân loại đúng. Hybrid từ chối {int(h.unknown)} cửa sổ, trong đó 367 Gaming và 2 Streaming. Độ chính xác trên phần Hybrid nhận dự đoán là {h.correct/(h.windows-h.unknown):.2%} với coverage {h.coverage:.2%}. Hai cách chọn validation có số lượt đi qua nhánh khác nhau, dù cùng kết quả test. Thời gian trong bảng là một lần đo cục bộ, chưa phải benchmark có lặp. SQL gốc và tổng hợp pandas mất {rep['legacy_query']['seconds']:.3f} giây.

[Ma trận đầy đủ cả Unknown](../results/original_confusion.csv) · [Tuyến dự đoán](../results/original_routing.csv) · [Mã phiên và luật](../configs/legacy_splits_and_rules.json) · [Dự đoán từng cửa sổ](../data/legacy_predictions.parquet)

## Đường đi của dữ liệu và rủi ro

1. [Tiền xử lý gốc](../../scripts/run_cold_ml.py#L171) bỏ hậu tố :số, gom byte mỗi giây theo phiên, ứng dụng và nhãn, nhân 8/1.000.000 để tính Mbps. Cửa sổ 30 s theo đồng hồ, không trượt, tối thiểu 10 giây quan sát. Tính mean_mbps, std_mbps (ddof 0), max_mbps, p95_mbps, burst_ratio = max/mean (0 nếu mean = 0) trên giây có dữ liệu. Không có RTT trong năm biến.
2. [Chia phiên](../../scripts/run_cold_ml.py#L279) xáo danh sách tên file đã sắp xếp bằng random.Random(42) theo nhãn nhị phân, làm tròn 20% test từng nhãn. RF 30 cây sâu tối đa 5. [Benchmark](../../scripts/benchmark_cold_path.py#L379) khởi tạo lại RNG 42 cho validation, [production](../../scripts/run_cold_ml.py#L320) dùng tiếp bộ sinh cũ.
3. StandardScaler, HDBSCAN (min_cluster_size 100, min_samples 15, prediction_data) và RF được fit trên toàn bộ train trước khi lập validation nội bộ. Nhánh luật dùng thành viên có độ mạnh ≥0,70. Chấp nhận đa số nếu purity ≥0,99 hoặc stump sâu 1, tối thiểu 15 mẫu mỗi lá. Luật cần ít nhất 30 cửa sổ validation từ hai phiên, đúng ≥99%. Validation nội bộ đã tham gia học cấu trúc cụm và scaler. Đây là điểm yếu của bước duyệt luật. Chưa có chứng cứ nhãn test ngoài đi vào fit trực tiếp.
4. [Routing](../../scripts/run_cold_ml.py#L382) dùng approximate_predict. Ngoài cụm, RF chỉ trả nhãn khi xác suất tối đa ≥1,0. RF dự phòng cho điểm còn lại. [Ma trận hai nhãn cũ](../../scripts/run_cold_ml.py#L441) bỏ các dự đoán Unknown, còn accuracy tính trên mọi cửa sổ. Dự đoán dashboard chứa cả train và test. Thời gian predict-all trong archive không phải độ trễ một mẫu.
5. [Mã thí nghiệm](../scripts/01_baseline.py) gọi truy vấn tạo cửa sổ gốc và trích nguyên khối fit/predict từ hai script, dừng trước khi ghi. Chỉ giới hạn HDBSCAN và thư viện tính toán về một luồng. Python hiện tại {rep['environment']['python']}, archive {rep['archive_python']}, không có khóa phiên bản thư viện lịch sử.

## Khả năng khôi phục cohort lịch sử

{table(recovery)}

Kiểm kê các tập con gồm file nguyên vẹn theo từng ứng dụng, bắt buộc khớp số event, RTT cực đại và tổng byte trong sai số làm tròn 0,005 MB của archive. Có {int((recovery.candidate_whole_file_subsets==0).sum())}/6 ứng dụng không có nghiệm. Archive cũng thiếu Crave và kết thúc trước bản hiện tại 3 giây. Thiếu bản chụp gốc, phiên hoặc offset, không thể xác định các đoạn file cũ. Không chọn một tập con theo độ chính xác. Kết quả này chỉ dùng cho audit, không dùng làm dữ liệu validation để chọn mô hình mới.

Tham khảo mô tả nguồn và thiết bị của Hassanein, Hashemi và Shirmohammadi (2025), [IEEE Data Descriptions](https://doi.org/10.1109/IEEEDATA.2025.3572868). File ở đây là bản tổng hợp theo giây. Không có mã người dùng, thiết bị hoặc trận đấu chuẩn trong schema.
"""
    write(REPORT/"original_model_audit.md",note+env_note("01",rep["commands"],"Cần Doris tại localhost và thông tin đăng nhập cục bộ có sẵn. Tạo lại trong bản sao nghiên cứu trống để bảo toàn artifact."))
    finish(1,"PARTIAL",[REPORT/"original_model_audit.md",SNAP,DATA/"doris_snapshot.json",DATA/"legacy_doris_30s.parquet",
        DATA/"legacy_predictions.parquet",CFG/"legacy_splits_and_rules.json",CFG/"requirements.lock",CFG/"protected_files.json",
        *[RESULTS/x for x in ["reproducibility.json","dataset_inventory.csv","original_baseline.csv","original_confusion.csv",
        "original_routing.csv","archive_recovery_checks.csv","source_session_counts.csv","archived_baseline_check.csv"]]],
        dict(snapshot=sha(SNAP)==source["sha256"],inventory=bool(inv.source_rows_equal_time_length_artt.all()),
        same_data=len(legacy)==inv.windows_30s.sum(),complete_confusion=checks,rf_and_hybrid=len(metrics)==8,
        archive_arithmetic=len(hist)==2),["Historical fact snapshot and its session manifest unavailable."])
if __name__=="__main__":
    main()
