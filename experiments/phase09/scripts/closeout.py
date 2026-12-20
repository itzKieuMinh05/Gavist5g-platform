from study import *
import re
def main():
    start=perf_counter()
    batches={
        "A":("study.py","application_session_distribution timestamp_gap_analysis","dataset_semantics dataset_quality_report","6.66 s source audit and all five feature caches; extra_checks.py also checked 122 originals and the prior manifest","Missing timestamps and source label identity unresolved."),
        "B":("study.py accounting.py","observation_policy_comparison sparse_window_evaluation per_application_coverage common_population_comparison full_candidate_metrics policy_class_metrics","","200.39 s primary grid plus 171.97 s independent rerun storing OOF","Same-group development only; eligible populations differ."),
        "C":("robust.py","conflicting_session_pairs dataset_version_comparison label_conflict_sensitivity","label_conflict_audit","C-F combined 238.63 s; individual wall times unavailable","V3 loses Crave; V2 seven-class results conditional on source-label assumption."),
        "D":("robust.py","feature_registry missingness_ablation feature_robustness feature_importance","","included in C-F 238.63 s","Predictive missingness does not establish its cause. Importance is impurity-based."),
        "E":("robust.py extra_checks.py sensitivity.py","regularization_comparison grouped_nested_cv learning_curve_by_session temporal_generalization domain_generalization overfitting_analysis development_trajectory_collisions rf_one_parameter_sensitivity","","included in C-F 238.63 s; RF sensitivity and paired bootstrap 22.22 s","Later data cover four classes, convenience sample; within-app spatial metadata may be correlated."),
        "F":("robust.py","multiclass_model_comparison hybrid_routing_analysis model_prediction_disagreement per_class_metrics session_performance","","included in C-F 238.63 s","Cluster geometry capped at 2000 training windows per fold."),
        "G":("progressive.py adaptive_latency.py","adaptive_window_comparison adaptive_routing_distribution observation_latency_comparison adaptive_paired_groups adaptive_computational_latency","adaptive_window_report","8.58 s adaptive OOF; supplemental timing in adaptive_computational_latency.csv","Latency sample uses 140 development anchors and one outer fold; no network transport."),
        "H":("progressive.py","open_set_evaluation unknown_detection_metrics rejection_threshold_analysis","open_set_report","42.58 s","One preassigned proxy per unknown; few groups per rare class."),
        "I":("timing.py operations.py","performance_benchmark inference_latency feature_extraction_benchmark model_resource_comparison in_memory_pipeline_overhead local_end_to_end_latency","","Three timed fits per worker, 70 single/25 batch repeats per stage; see per-operation exact times","No live transport or DB I/O in benchmark. Model-size comparison counts serialized learned state."),
        "J":("literature.py papers.py","verified_papers sota_literature_comparison sota_reproduction_results sota_comparability_matrix","SOTA_REVIEW","Measured fold fit times recorded in sota_reproduction_results.csv","Two adaptations only. Published channels, targets, datasets and hardware differ."),
        "K":("freeze.py synthesis.py","candidate_validation candidate_classes selection_pareto","MODEL_SELECTION","17.50 s grouped scoring and final development fits","Exploratory selection only. No new independent test."),
        "L":("finalize.py closeout.py","","PHASE09_FINAL_REPORT EXECUTIVE_SUMMARY PROFESSOR_FEEDBACK_TRACEABILITY PRODUCTION_INTEGRATION_PLAN EXPERIMENT_REPRODUCIBILITY","report rendering 6.92 s; final regression test timed separately","Historical full snapshot for original 99.91% still absent.")}
    idx=[]
    for k,(scripts,results,reports,elapsed,lim) in batches.items():
        idx.append(dict(phase="09"+k,scripts=scripts,result_files="|".join("results/"+n+".csv" for n in results.split()),reports="|".join("reports/"+n+".md" for n in reports.split()),runtime=elapsed,limitations=lim))
    out("subphase_register",idx)
    env=environment();save(P/"configs"/"environment.json",env)
    secs=read(P/"logs"/"prior_integrity.json")
    st=perf_counter();proc=subprocess.run([sys.executable,"-B",str(P/"tests"/"verify.py")],capture_output=True,text=True)
    write(P/"logs"/"verification.txt",proc.stdout+proc.stderr+f"\nElapsed {perf_counter()-st:.3f} seconds.\n")
    assert proc.returncode==0
    report("EXPERIMENT_REPRODUCIBILITY",f"""# Phạm vi, dữ liệu và tái lập

Snapshot đọc từ Doris được khóa bằng SHA-256 {sha(SNAP)}. Manifest nhóm versioned ở thư mục experiments/results của giai đoạn cũ. Đối soát 122 SHA-256 CSV gốc, 88 tệp nền tảng và {secs['prior_artifacts']} artifact lịch sử. Các fold ngoài giữ đủ bảy lớp, nhóm test lịch sử được loại trước khi tạo ma trận học. Kiểm kê nguồn dữ liệu theo từng tệp nằm trong prior_integrity.json. Ứng viên V2 có 86 phiên và 76 nhóm. V1 chỉ khôi phục tệp thuộc nhóm development.

Máy {env['cpu']}, RAM {env['ram_gib']:.2f} GiB, Python {env['python']}. Các phép học cố định seed 42, BLAS và bộ học giới hạn một luồng. Benchmark riêng tiến trình và ghim CPU logic. Một số phép học độc lập chạy đồng thời, nên thời gian fit trong các nghiên cứu phụ chỉ mang tính mô tả. [Môi trường](../configs/environment.json) · [Thông số đã khóa](../configs/candidate_lock.json) · [Nhật ký các subphase](../results/subphase_register.csv).

Kiểm tra bản hiện có từ thư mục gốc.

~~~powershell
.\\experiments\\.venv\\Scripts\\python.exe -B experiments/phase09/tests/verify.py
~~~

Để tái lập, chuẩn bị bản sao workspace giữ toàn bộ Phase 01–08 cùng snapshot và thư viện đã khóa. Trong **bản sao** của phase09 chỉ giữ scripts/ và tests/. Mỗi script từ chối ghi đè kết quả CSV. Thứ tự chạy bằng cùng Python như lệnh trên, thay đường dẫn script tương ứng.

~~~text
study.py
accounting.py
robust.py
sensitivity.py (sau progressive.py)
progressive.py
adaptive_latency.py
literature.py
papers.py
timing.py
freeze.py
operations.py
extra_checks.py
finalize.py
closeout.py
~~~

Chạy progressive.py trước sensitivity.py. Để đo thời gian ổn định hơn, chạy từng lệnh tuần tự. Các số kiểm tra lịch sử có chủ đích gắn với snapshot cụ thể. Năm hình PNG ở figures/. Tập kiểm tra nội bộ xác nhận đếm cửa sổ, tính hữu hạn, ngưỡng, tách nhóm, artifact và kích thước các bảng. Kiểm tra SHA trong logs/phase09_manifest.json khi di chuyển thư mục.

Các bảng F1 theo nhóm dữ liệu tính trên nhãn hiện diện trừ khi đã định rõ bảy nhãn. Trong per_application_coverage.csv, cột macro_f1 chỉ xét mẫu mang nhãn thật đó. Dùng policy_class_metrics.csv cho precision, recall và F1 một-chống-còn-lại đúng trên quần thể đầy đủ. Đơn vị ms cho timing, s cho quan sát và huấn luyện, MiB cho bộ nhớ. Tổng độ trễ cục bộ gồm thời gian quan sát giả định cộng thời gian xử lý. Khoảng tin cậy dùng bootstrap nguyên nhóm, không nhân cỡ mẫu khi phát lại.

Các mã thời gian riêng C–F không được thu độc lập. Nhật ký lưu thời gian chung thay vì phân bổ giả cho từng bước. Điểm thiếu trong báo cáo học thuật dùng N/A. [Phương pháp thu thập](dataset_semantics.md) và [quyết định V3/V2](label_conflict_audit.md).
""".replace("sensitivity.py (sau progressive.py)\nprogressive.py","progressive.py\nsensitivity.py"))
    # Add the measured adaptive latency as a separate appendix to keep the earlier report immutable.
    report("adaptive_latency_measurement","# Chi phí suy luận lũy tiến\n\nCùng 140 mốc fold 0, thứ tự phương án xáo theo mốc, năm mốc làm nóng. Tính cả trích biến, dự đoán và isotonic hợp lệ ở mỗi stage. Đã đối chiếu từng nhãn với OOF. p95 tổng gồm thời gian chờ quan sát.\n\n"+pd.read_csv(R/"adaptive_computational_latency.csv").to_markdown(index=False,floatfmt=".3f"))
    for r in idx:
        for group in ["reports","result_files"]:
            for path in filter(None,r[group].split("|")):assert (P/path).is_file(),path
    for doc in (P/"reports").glob("*.md"):
        for link in re.findall(r"\]\(([^)\n]+)\)",doc.read_text(encoding="utf8")):
            if not link.startswith(("http:","https:","#")):assert (doc.parent/link).resolve().exists(),(doc,link)
    files={str(p.relative_to(P).as_posix()):sha(p) for p in sorted(P.rglob("*")) if p.is_file() and "__pycache__" not in p.parts and "mpl" not in p.parts and p.name!="phase09_manifest.json"}
    save(P/"logs"/"phase09_manifest.json",dict(utc=now(),phase="09",historical_test_evaluations=0,files=files,verified=len(files),checks="logs/verification.txt",closeout_seconds=perf_counter()-start))
    print("Signed off local checks",len(files),"artifacts")
if __name__=="__main__":main()
