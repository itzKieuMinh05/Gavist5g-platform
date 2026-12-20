"""Evidence and limitations for the CPU-only benchmark."""
from common import *
from heldout import sealed_pass,LOCK,PASSFILE
BENCH=ROOT/"benchmarks"
def load(stem):
    return pd.read_csv(RESULTS/(stem+".csv"))
def main():
    guard(6);lock=sealed_pass()
    plan=read(BENCH/"design.json");end=read(BENCH/"completed.json")
    tasks=["binary","multiclass","hierarchical"]
    tables=[load(t+"_model_comparison") for t in tasks]
    df=pd.concat(tables,ignore_index=True).set_index("id",drop=False)
    p=load("inference_benchmark");train=load("training_benchmark")
    assert set(df.id)==set(lock["models"])==set(train.id)==set(p.id)
    assert len(p)==len(df)*6 and len(train)==len(df)
    assert p.groupby(["stage","batch","id"]).size().eq(1).all()
    assert p[p.batch==1].repeats.eq(plan["samples"]["1"]).all() and p[p.batch==128].repeats.eq(plan["samples"]["128"]).all()
    assert np.allclose(p.mean_ms*p.throughput_windows_s,p.batch*1000)
    assert (p.p99_ms>=p.p95_ms).all() and (p.p95_ms>=p.p50_ms).all()
    assert p.disagreements.sum()==0 and p.checked_predictions.sum()==len(df)*2*(420+128*180)
    assert (train.working_set_peak_mib>=train.working_set_to_inference_mib).all()
    original=load("final_test_metrics").set_index("id")
    assert np.array_equal(df.accuracy,original.loc[df.index,"accuracy"]) and np.array_equal(df.macro_f1,original.loc[df.index,"macro_f1"])
    chosen=lock["selections"]
    ids=list(dict.fromkeys([chosen["binary"],"legacy_binary_RF_A30","binary_RF_ABCD30","binary_Hybrid_ABCD30",
           chosen["application"],"fixed_multiclass_Hybrid_ABCD60","fixed_multiclass_XGBoost_ABCD60",
           "fixed_multiclass_LightGBM_ABCD60","multiclass_RF_ABCD30","multiclass_Hybrid_ABCD30",chosen["hierarchical"]]))
    key=df.loc[ids,["id","accuracy","macro_f1","single_combined_mean_ms","single_combined_p50_ms",
                   "single_combined_p95_ms","single_combined_p99_ms","batch_windows_s"]]
    costs=df.loc[ids,["id","model_mib","fit_mean_s","fit_sd_s","fit_cpu_pct","fit_peak_sampled_mib",
                     "inference_peak_mib","lifetime_peak_mib"]]
    split=df.loc[ids,["id","single_extract_p50_ms","single_predict_p50_ms","single_combined_p50_ms",
              "batch_extract_p50_ms","batch_predict_p50_ms","batch_combined_p50_ms","batch_combined_us_window"]]
    route=load("paired_hybrid_benchmark")
    effect=route[["hybrid","cluster_coverage","fallback_windows","accuracy_delta","macro_f1_delta",
         "single_p50_ratio","batch_throughput_ratio","size_ratio"]]
    alt=load("interleaved_latency")
    ratios=alt[alt.contrast=="hybrid"].pivot(index="alternative",columns="batch",values="paired_ratio_p50").rename(
         columns={1:"paired_single_ratio",128:"paired_batch_ratio"})
    r=route.set_index("hybrid").join(ratios,validate="1:1").reset_index()
    assert r.paired_batch_ratio.notna().all()
    offline=load("offline_replay")
    components=offline.pivot(index="id",columns="stage",values="p50_ms").reset_index()
    totals=offline[offline.stage=="total_local"][["id","raw_events","windows","mean_ms","sd_ms","p50_ms","p95_ms"]]
    mainrow=df.loc[chosen["application"]];fast=df.loc[chosen["binary"]]
    hc=r[r.hybrid=="fixed_multiclass_Hybrid_ABCD60"].iloc[0]
    rejected=df.loc["multiclass_HDBSCAN_ABCD30"]
    assert rejected.unknown==rejected.windows and pd.isna(rejected.accepted_macro_f1)
    binary_route=df.loc["binary_HDBSCAN_ABCD30"]
    stages=load("latency_by_route")
    route_single=stages.query("stage=='combined' and id in ['binary_Hybrid_ABCD30','fixed_multiclass_Hybrid_ABCD60']")
    hierarchy=load("final_test_hierarchy").query("id=='hierarchical_XGBoost_ABCD30'").iloc[0]
    exact=load("final_test_paired")
    same=exact[exact.alternative=="fixed_multiclass_Hybrid_ABCD60"].iloc[0]
    mrow=p[(p.id==mainrow.id)&(p.batch==1)&(p.stage=="combined")].iloc[0]
    hdr="# Phase 06 · Độ chính xác và chi phí tính toán"
    report=hdr+f"""

**PASS** · Đo {len(df)} cấu hình đã khóa. {int(p.checked_predictions.sum()):,} dự đoán được đối chiếu trong hai phép đo có suy luận, {int(p.disagreements.sum())} khác biệt so với dự đoán test gốc. Không chọn lại mô hình.

## Hai cấu hình đã chọn

- RF 7 ứng dụng quan sát {int(mainrow.width_s)} giây. Từ ma trận giây đã căn tới nhãn, trung vị một mẫu {mainrow.single_combined_p50_ms:.3f} ms, p95 {mainrow.single_combined_p95_ms:.3f} ms. Với lô 128 mẫu đạt {mainrow.batch_windows_s:,.0f} cửa sổ/giây. Độ lệch chuẩn giữa trung bình sáu khối đo một mẫu là {mrow.part_mean_sd_ms:.3f} ms. Tệp mô hình {mainrow.model_mib:.3f} MiB.
- XGBoost nhị phân quan sát {int(fast.width_s)} giây. Trung vị {fast.single_combined_p50_ms:.3f} ms, p95 {fast.single_combined_p95_ms:.3f} ms và thông lượng lô {fast.batch_windows_s:,.0f} cửa sổ/giây. Quyết định ở Phase 05 ưu tiên cửa sổ ngắn trong biên điểm đã đặt. Hai dòng này khác tác vụ và mẫu, không dùng để tính tỷ số tăng tốc.

Đối chứng phân cấp XGBoost mất {df.loc[chosen['hierarchical'],'single_combined_p50_ms']:.3f} ms ở trung vị với cửa sổ 30 giây. Trong {int(hierarchy.wrong_total)} lỗi, {int(hierarchy.gate_errors)} lỗi do chọn sai nhóm và {int(hierarchy.child_errors_with_right_gate)} lỗi do phân loại ứng dụng trong đúng nhánh. [Phân rã lỗi](../results/final_test_hierarchy.csv).

Các số trên chỉ phản ánh khâu tính toán cục bộ sau khi có dữ liệu. Thời gian đầu tiên nhận được nhãn còn phụ thuộc vị trí bắt đầu trong cửa sổ, mật độ quan sát, hàng đợi, thời gian đến muộn và các bước vận chuyển.

## Giao thức

1. Đọc [khóa mô hình](../configs/model_lock.json), kiểm tra lại hash của mô hình và [dự đoán test](../evaluation/test_pass.json). Tải đúng tệp joblib, không dùng kết quả huấn luyện đo tốc độ để thay thế. Chạy tuần tự từng tiến trình con, thứ tự mô hình xáo một lần với seed 42. Python, thư viện và dữ liệu dùng chung. Ghép affinity của từng tiến trình với CPU logic {plan['logical_cpu']}. BLAS, OpenMP và bộ học giới hạn một luồng, kiểm tra cấu hình thư viện trong từng tiến trình.
2. Đọc lại giây quan sát từ snapshot Doris và căn theo quy tắc Phase 03. Kiểm tra tên phiên, thời gian và giá trị ma trận khớp với dữ liệu được chấm. Mỗi độ dài có một [lịch phát lại](../benchmarks/workloads/) chung theo phép hoán vị lặp của cửa sổ, giữ nguyên mẫu và thứ tự cho mọi mô hình cùng độ dài. Độ dài 10, 30, 60 giây lần lượt có {plan['workloads']['10']['windows']:,}, {plan['workloads']['30']['windows']:,}, {plan['workloads']['60']['windows']:,} cửa sổ test. Các lô 128 đi qua tất cả các cửa sổ. Phép đo đơn sử dụng 420 cửa sổ khác nhau. Các lần lặp đo thời gian không làm tăng cỡ mẫu thống kê của độ chính xác.
3. Mỗi công đoạn và kích thước lô làm nóng 12 lần, sau đó 420 yêu cầu đơn hoặc 180 yêu cầu lô 128. Chia sáu khối, luân phiên thứ tự công đoạn để giảm ảnh hưởng nhiệt và cache. Đồng hồ tường perf_counter_ns dùng {plan['timer']['implementation']}. Giữ GC thông thường trong khối. Truy xuất chỉ số, tạo lô và so khớp đầu ra nằm ngoài khoảng bấm giờ mỗi yêu cầu.
4. Extract bắt đầu từ mảng băng thông và RTT đã căn, kết thúc ở vector đặc trưng. Predict bắt đầu từ vector có sẵn, gồm điền thiếu, chuẩn hóa cần thiết, mô hình, định tuyến và giải mã nhãn. Combined đo trực tiếp từ mảng tới nhãn trong cùng lời gọi. Không cộng các phân vị riêng để suy ra phân vị tổng.
5. Báo trung bình, độ lệch chuẩn mẫu, trung vị, p95, p99, cực trị và phân vị nội suy tuyến tính. Thông lượng bằng tổng số cửa sổ chia tổng giây tính toán trong các yêu cầu. Đơn vị ms cho toàn bộ yêu cầu, cột us_window chia trung bình theo cỡ lô. p99 của lô nhạy với một vài mẫu chậm. Không suy ra cam kết độ trễ từ máy dùng chung hoặc giả định xử lý lô tức thời.
6. Thời gian fit đo từ khởi tạo mô hình đến kết thúc học trên toàn development ở cấu hình đã khóa. Một lượt làm nóng và năm lượt đo mới. Gồm preprocessing khi fit, HDBSCAN và RF dự phòng nếu có. Không tính tìm kiếm CV, đọc dữ liệu, tạo cửa sổ, lưu tệp hay đoán trên test. Báo riêng kích thước tệp joblib đã nén mức 3.
7. CPU tiến trình dùng process_time_ns. Cột block_cpu_pct_one_core là tổng CPU chia thời gian tường của các khối × 100, bao gồm kiểm tra đầu ra và chi phí vòng lặp trong khối, khác phạm vi của đồng hồ từng yêu cầu. Bộ đếm CPU trên Windows có bước thực tế thô ở thời lượng ngắn, nhất là Dummy. Không suy diễn điện năng hoặc phần trăm toàn máy.
8. Đỉnh working set do Windows ghi đến hết suy luận và đến cuối tiến trình gồm interpreter, thư viện, dữ liệu và mô hình. Không dùng số này như kích thước riêng mô hình. Tiến trình cha lấy mẫu RSS với chu kỳ đích 10 ms, trung vị thực tế qua các tiến trình {train.monitor_interval_median_ms.median():.2f} ms. Đỉnh trong fit và từng công đoạn dùng mẫu RSS và giá trị biên, có thể bỏ sót đỉnh ngắn. Một MiB bằng 1.048.576 byte. Máy dùng chung có thể bị ảnh hưởng bởi tiến trình nền, nhiệt độ và tần số CPU.

[Thiết kế, CPU và phiên bản](../benchmarks/design.json) · [Dữ liệu thời gian gốc](../benchmarks/timings/) · [Mẫu RAM](../benchmarks/memory/) · [Mỗi khối đo](../results/latency_blocks.csv).

## Độ chính xác, độ trễ và thông lượng

Các dòng có ID khác độ dài, bộ biến hoặc cách phân loại đại diện các tải công việc khác nhau. Trong hai hình so sánh chính chỉ dùng cùng ABCD, 30 giây, cùng 2.325 cửa sổ và cùng ngân sách nested CV. Unknown được tính sai. HDBSCAN đơn lẻ thường không trả đủ nhãn, cần đọc thêm decision_coverage.

{table(key,5)}

![Độ trễ và chất lượng](../figures/benchmark/accuracy_latency.png)

[Nhị phân](../results/binary_model_comparison.csv) · [Đa lớp trực tiếp](../results/multiclass_model_comparison.csv) · [Phân cấp](../results/hierarchical_model_comparison.csv) · [Toàn bộ phân vị, thông lượng, RAM và CPU](../results/inference_benchmark.csv).

### Phân rã thời gian

{table(split,4)}

![Ba công đoạn](../figures/benchmark/latency_stages.png)

### Huấn luyện và tài nguyên

{table(costs,4)}

![Tốc độ và bộ nhớ](../figures/benchmark/resources.png)

[Chi tiết fit](../results/training_benchmark.csv). Mỗi fit có năm phép đo nên phân vị cao của fit chỉ dùng để mô tả.

## RF và Hybrid ghép cặp

Trong mỗi cặp, RF dự phòng có đúng tham số của RF độc lập. Delta là Hybrid trừ RF. Tỷ số bằng Hybrid chia RF. Tỷ số thời gian trên 1 nghĩa là chậm hơn, tỷ số thông lượng trên 1 nghĩa là nhanh hơn. Điểm định tuyến dùng tất cả cửa sổ đủ điều kiện. Các dự đoán bị cụm từ chối được RF xử lý.

Với ABCD 30 giây, HDBSCAN đơn lẻ ở tác vụ 7 lớp từ chối cả {int(rejected.windows):,} cửa sổ. Macro F1 có điều kiện trên mẫu được nhận không xác định. Hybrid chuyển tất cả về RF. Trong bài toán nhị phân, HDBSCAN nhận {int(binary_route.windows-binary_route.unknown):,}/{int(binary_route.windows):,} cửa sổ. Điểm cao trên phần được nhận không đại diện cho phần còn lại.

{table(effect,6)}

Với ABCD 60 giây, Hybrid dùng cụm cho {hc.cluster_coverage:.2%} mẫu và thay đổi {int(same.changed)} nhãn so với RF. Tỷ số trung vị độ trễ một mẫu ở hai tiến trình riêng là {hc.single_p50_ratio:.2f}. Chênh lệch Macro F1 bằng {hc.macro_f1_delta:+.6f}. [Cặp chính](../results/paired_hybrid_benchmark.csv) · [Chênh lệch chỉ số phân loại](../results/final_test_paired.csv).

![Định tuyến và tài nguyên](../figures/benchmark/hybrid_routing.png)

Kiểm tra bổ sung chạy hai mô hình cùng tiến trình, luân phiên thứ tự ở từng yêu cầu trên đúng đầu vào. Sau 12 lượt làm nóng dùng 180 cặp đơn và 90 cặp lô. Báo trung vị tỷ số từng cặp, khác với tỷ số hai trung vị. Phép này kiểm tra độ nhạy của kết luận với thứ tự chạy. Giữ riêng, không gộp vào số đo chính.

{table(r[["hybrid","paired_single_ratio","paired_batch_ratio"]],4)}

[Đối chứng đổi thứ tự](../results/interleaved_latency.csv) · [Toàn bộ mẫu](../results/interleaved_samples.csv).

### Vai trò của từng nhánh

Ghép 420 yêu cầu đơn với quyết định định tuyến đã lưu. Thời gian gồm cả tạo đặc trưng. Với nhị phân ABCD30, cụm xử lý 213/420 mẫu đơn nhưng chỉ 1.153/2.325 mẫu trên toàn test. Khi tỷ lệ này ở sát 50%, trung vị chung rất nhạy với mẫu đo. Mẫu cần RF dự phòng phải trả chi phí của cả hai bước. Một lô chứa cả hai nhánh có thể mất lợi thế xử lý nhanh của nhánh cụm. Ở cả bảy cặp đo luân phiên, trung vị thời gian lô Hybrid đều cao hơn RF.

{table(route_single[["id","route","subset","fraction","rf_p50_ms","hybrid_p50_ms","hybrid_p95_ms"]],4)}

[Các phép đo phân theo nhánh](../results/latency_by_route.csv).

## Từ các sự kiện đã nằm trong RAM

Phát lại toàn bộ 26 phiên thành một tập lớn mỗi lượt, ba lần làm nóng, 40 lần lặp. Tổng hợp bản ghi theo giây, căn và lọc cửa sổ, trích đặc trưng rồi suy luận. Kiểm tra từng nhãn với bản test đã lưu. Đơn vị ms cho **toàn bộ tập**. Không gồm truy vấn Doris, đọc parquet, truyền dữ liệu, chờ sự kiện, hàng đợi, ghi kết quả hay tải mô hình. Đây là phép đo offline, không thay thế số liệu một mẫu ở trên hoặc thời gian thực của pipeline.

{table(components,3)}

{table(totals,3)}

[Chi tiết theo bước](../results/offline_replay.csv) · [Từng lần chạy](../results/offline_replay_samples.csv). Chưa đo đồng thời nhiều yêu cầu, lưu lượng vận hành hoặc tích hợp. Chưa sửa nền tảng.
"""
    scripts=["06_benchmark.py","06_collect.py","06_interleave.py","06_replay.py","06_figures.py","06_routes.py","06_report.py"]
    write(REPORT/"benchmark_methodology.md",report+env_note("06",scripts,
        "Tiến trình 06_benchmark khởi chạy bench_worker riêng từng ID. Dùng cùng tệp khóa, giữ nguyên các lần đo đã có."))
    outputs=[REPORT/"benchmark_methodology.md",*list(pth for pth in BENCH.rglob("*") if pth.is_file()),
        *[ROOT/"scripts"/s for s in [*scripts,"bench_worker.py"]],*(FIG/"benchmark").glob("*"),
        *[RESULTS/(s+".csv") for s in ["training_benchmark","inference_benchmark","latency_blocks","paired_hybrid_benchmark",
           "binary_model_comparison","multiclass_model_comparison","hierarchical_model_comparison","interleaved_latency",
           "interleaved_samples","offline_replay","offline_replay_samples","latency_by_route"]]]
    finish(6,"PASS",outputs,dict(full_cohort=len(df)==len(lock["models"]),all_stages=len(p)==6*len(df),
        no_differences=p.disagreements.sum()==0,fit_repeats=train.repeats.eq(5).all(),thread_limits=p.threads.eq(1).all(),
        latency_distributions=np.isfinite(p.p99_ms).all(),memory=train.working_set_peak_mib.gt(0).all(),
        reports=len(tables)==3,alternate_order=len(alt)==2*(len(route)+5),offline_replay=offline.repeats.eq(40).all(),
        prediction_hash_unchanged=sha(PASSFILE)==plan["test_pass_sha256"],figures=len(list((FIG/"benchmark").glob("*.png")))==4))
    print(table(key,5));print(table(effect,5))
if __name__=="__main__":main()
