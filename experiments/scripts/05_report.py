"""Check the sealed test reduction and record Phase 05."""
from common import *
from heldout import *
from learners import labels
from ablate import INTER5,OOF5,PLAN5
def data(stem):
    return pd.read_csv(RESULTS/(stem+".csv"))
def main():
    lock=sealed_pass();record=read(PASSFILE)
    choices=lock["selections"]
    m=data("final_test_metrics").set_index("id",drop=False)
    assert set(m.index)==set(lock["models"])
    cm=data("final_test_confusion")
    per=data("final_test_classes")
    sessions=data("final_test_sessions")
    for mid,r in m.iterrows():
        v=cm[cm.id==mid]
        c=v.pivot(index="actual",columns="prediction",values="count")
        labs=list(labels(r.task))
        a=c.loc[labs,labs+["Unknown"]].to_numpy()
        tp=a.diagonal();support=a.sum(axis=1)
        f1=2*tp/(support+a[:,:len(labs)].sum(axis=0))
        assert a.sum()==r.windows and tp.sum()==r.correct and int(a[:,-1].sum())==r.unknown
        assert np.allclose([tp.sum()/a.sum(),f1.mean(),np.average(f1,weights=support),(tp/support).mean()],
                           [r.accuracy,r.macro_f1,r.weighted_f1,r.balanced_accuracy],atol=1e-12,rtol=1e-12)
        assert np.allclose(per[per.id==mid].set_index("label").loc[labs,"f1"],f1)
        assert sessions[sessions.id==mid].correct.sum()==r.correct
        assert r.bootstrap_draws==2000 and 200<=r.complete_draws<=2000
    rank=data("selection_ranking")
    selections=rank[rank.selected]
    assert dict(zip(selections.scope,selections.id))==choices
    for scope,s in rank.groupby("scope"):
        g=s[s.val_macro_f1>=s.val_macro_f1.max()-.01-1e-12]
        u=g[g.width_s==g.width_s.min()]
        assert u.dev_us_per_window.notna().all()
        c=u[u.dev_us_per_window<=u.dev_us_per_window.min()*1.05+1e-10]
        assert choices[scope] in set(c.id) and np.isclose(c.val_macro_f1.max(),s[s.selected].val_macro_f1.iloc[0])
    top=selections[["scope","id","val_macro_f1","sd","gap_to_leader","dev_us_per_window"]]
    focus=choices["application"]
    app=m.loc[focus]
    binary=m.loc[choices["binary"]]
    ref=m.loc["legacy_binary_RF_A30"]
    ids=list(dict.fromkeys([*choices.values(),"legacy_binary_RF_A30","binary_RF_ABCD30","binary_Hybrid_ABCD30",
                            "multiclass_RF_ABCD30","multiclass_Hybrid_ABCD30","hierarchical_XGBoost_ABCD30"]))
    perf=m.loc[ids,["id","width_s","windows","correct","accuracy","balanced_accuracy","macro_f1","weighted_f1"]]
    ci=m.loc[ids,["id","accuracy_low","accuracy_high","macro_f1_low","macro_f1_high","complete_draws","groups_with_errors"]]
    unit=m.loc[ids,["id","window_coverage","signal_coverage","mean_session_accuracy","session_weighted_macro_f1",
               "session_vote_accuracy","session_vote_ties","worst_session_accuracy"]]
    cl=per[per.id==focus][["label","sessions","groups","support","precision","recall","f1","mean_session_recall"]]
    mc=cm[(cm.id==focus)&(cm.actual!=cm.prediction)&(cm["count"]>0)].nlargest(6,"count")
    hierarchy=data("final_test_hierarchy")
    routes=data("final_test_routing")
    paired=data("final_test_paired")
    interesting=paired[paired.alternative.isin(["multiclass_Hybrid_ABCD30","binary_Hybrid_ABCD30","hierarchical_XGBoost_ABCD30"])]
    high=sessions[sessions.id==focus].copy()
    high["errors"]=high.windows-high.correct
    worst=high.groupby("group",as_index=False).agg(windows=("windows","sum"),errors=("errors","sum"),
              sessions=("session_id","size"),classes=("actual",lambda v:", ".join(sorted(set(v))))).nlargest(4,"errors")
    col=data("final_test_collision_sensitivity")
    col=col[col.id.isin(choices.values())&col.removed_rule.eq("near_1pct_inclusive")]
    infl=data("final_test_group_influence")
    infl=infl[infl.id.isin(choices.values())].groupby("id",as_index=False).agg(
         min_acc=("accuracy","min"),max_acc=("accuracy","max"),complete=("all_labels","sum"),
         min_f1=("macro_f1","min"),max_f1=("macro_f1","max"))
    highest=data("feature_ablation")
    grid=highest[highest.eligible]
    val=grid[grid.task.eq("multiclass")&grid.width_s.eq(30)&grid.model.eq("RF")].set_index("bundle")
    cover=data("window_coverage").query("split=='test' and window_s==60")
    sparse=data("coverage_sensitivity").query("task=='multiclass' and width_s==60 and score_rule=='any_observed'").set_index("fit_rule")
    assert app.width_s==60 and app.model=="RF" and cover.kept.sum()==app.windows
    assert int(cover[cover.application=="Netflix"].kept.iloc[0])==3
    report=f"""# Phase 05 · Chọn mô hình, kiểm tra overfitting và đánh giá test

**PASS** · Quyết định dùng dữ liệu development được khóa lúc {lock['locked_utc']}. Lần suy luận test duy nhất cho {len(m)} cấu hình đã định trước diễn ra từ {record['started_utc']} đến {record['finished_utc']}. Kết quả dưới đây giữ nguyên lựa chọn đó. Không có thay đổi production.

**Ứng dụng.** {focus} dự đoán đúng {int(app.correct):,}/{int(app.windows):,} cửa sổ ({app.accuracy:.3%}), Macro F1 {app.macro_f1:.5f}. Trung bình accuracy khi mỗi phiên có trọng số bằng nhau là {app.mean_session_accuracy:.3%}.

**Giới hạn quan trọng.** Chỉ {int(app.windows):,}/{int(app.candidate_windows):,} khoảng 60 giây đủ điều kiện ({app.window_coverage:.2%}), chứa {app.signal_coverage:.2%} số giây đã ghi. Netflix chỉ có 3 cửa sổ qua ngưỡng trong 154 khoảng ứng viên. PrimeVideo có 19 cửa sổ từ một phiên. Trong 16 lỗi, 14 lỗi là nhầm giữa các trò chơi. Không thể dùng mức 98,58% để suy ra chất lượng trên phần thời gian đã bị loại.

**Hai nhóm.** {binary.id} đạt {binary.accuracy:.3%}, Macro F1 {binary.macro_f1:.5f}. Đối chứng RF với đúng 30 cây sâu 5, năm đặc trưng cũ và cách chia mới đạt {int(ref.correct):,}/{int(ref.windows):,} ({ref.accuracy:.4%}). Đợt cũ có 1.114 cửa sổ test. Không đối chiếu hai tỷ lệ như phép đo trên cùng mẫu.

## Cách chọn trước test

Trong các cấu hình đủ nhãn và đủ 86 phiên, giữ những phương án có Macro F1 trung bình bốn fold cách đỉnh tối đa 0,01. Ưu tiên cửa sổ ngắn, sau đó xét chi phí trên development trong biên 5% quanh mức thấp nhất. Chọn Macro F1 cao nhất trong nhóm đó. [Quy tắc đã đăng ký](evaluation_protocol.md) · [Quyết định trước test](pretest_decision.md) · [Điểm xếp hạng](../results/selection_ranking.csv) · [Khóa và hash](../configs/model_lock.json) · [Biên bản suy luận](../evaluation/test_pass.json).

{table(top,6)}

Scope application xét chung phương pháp trực tiếp và phân cấp. Cột dev_us_per_window dùng 21 batch development cỡ 128 sau khi làm nóng, đo từ ma trận giây đã căn tới nhãn. Cột này dùng cho lựa chọn. Benchmark kiểm soát ở Phase 06 đo lại cả phân vị và tải một mẫu.

## Kết quả development cần đọc cùng test

Ở 30 giây, RF cố định cho 7 lớp có Macro F1 trung bình {val.loc['A','val_macro_f1']:.4f} với năm biến ban đầu, {val.loc['AB','val_macro_f1']:.4f} khi mở rộng băng thông, {val.loc['C','val_macro_f1']:.4f} cho RTT kèm số giây hợp lệ, {val.loc['ABC','val_macro_f1']:.4f} khi kết hợp và {val.loc['ABCD','val_macro_f1']:.4f} với thêm đặc trưng thời gian. Kết quả có thể phụ thuộc mạnh vào phiên và độ phủ. Xem [kiểm tra trên development](development_diagnostics.md) và [phân tích cơ chế nhị phân](binary_mechanism.md), gồm phép bỏ cả hai phía của tín hiệu chồng lấn, so cách chia, xáo nhãn, phép đổi môi trường và thử các nhóm theo thời gian.

![So sánh ablation](../figures/learning_curves/ablation_30s.png)

![Quan sát và độ phủ](../figures/learning_curves/window_tradeoff.png)

![Đường học Macro F1](../figures/learning_curves/sessions_macro_f1.png)

[Đường học accuracy](../figures/learning_curves/sessions_accuracy.png) · [Đường kiểm tra độ phức tạp RF](../figures/learning_curves/validation_rf.png).

## Test theo 20 nhóm thu, 26 phiên

Chọn trước khi chấm. Các đối chứng dưới đây hỗ trợ giải thích cơ chế. Các dòng khác trong [bảng đầy đủ](../results/final_test_metrics.csv) giữ nguyên trạng thái đối chứng dù đạt điểm cao. Mỗi hàng quy về đúng cửa sổ đạt điều kiện của độ dài đó. So sánh hai độ dài không phải so trên cùng tập cửa sổ.

{table(perf,6)}

Balanced accuracy là trung bình recall của các nhãn thật. Weighted F1 dùng số cửa sổ thật của từng lớp. Unknown vẫn được tính là sai và xuất hiện ở cột riêng trong ma trận. Đánh giá độc lập với nhóm thu dùng huấn luyện. Đây là holdout nội bộ, bao gồm dữ liệu từng vào kiểm toán công thức cũ. Để xác nhận bên ngoài cần đợt thu mới.

### Độ bất định theo nhóm

Phân vị 95% từ 2.000 lần resample 20 nhóm thu có hoàn lại. Mọi file và cửa sổ trong nhóm đi cùng nhau. Accuracy dùng mọi lần. Macro F1 chỉ lấy mẫu có đủ nhãn thật nên khoảng của nó có điều kiện. Complete_draws là số lần như vậy. Chỉ có một nhóm PrimeVideo, hai nhóm Netflix. Kết quả gần 1 và khoảng hẹp hay suy biến không chứng minh lỗi tương lai bằng 0. Không bao gồm biến thiên từ chọn mô hình hoặc huấn luyện lại.

{table(ci,6)}

Độ phủ và góc nhìn mỗi phiên. Window_coverage có mẫu số gồm cả các khoảng rỗng. Signal_coverage là phần giây có bản ghi nằm trong cửa sổ được giữ. Mean_session_accuracy lấy trung bình accuracy qua các phiên. Session_weighted_macro_f1 cho mỗi cửa sổ trọng số 1/số cửa sổ của phiên. Session_vote_accuracy cho mỗi phiên một phiếu đa số trên toàn phiên, chọn nhãn đầu theo thứ tự chữ khi hòa. Bỏ phiếu cần quan sát cả phiên, không phù hợp để báo độ trễ trực tuyến.

{table(unit,5)}

### Theo ứng dụng của phương án chính

{table(cover[["application","sessions","candidates","kept","empty","window_coverage","signal_coverage"]],5)}

Kiểm tra bổ sung ở development, giữ nguyên RF và đặc trưng ABCD 60 giây. Khi chấm tất cả khoảng có ít nhất một giây, RF học với ngưỡng chính đạt Macro F1 gộp {sparse.loc['primary','macro_f1_present']:.4f}. Nếu học cả khoảng thưa, Macro F1 đạt {sparse.loc['any_observed','macro_f1_present']:.4f} trên chính mẫu đó. Đây là giả thuyết cho đợt xác nhận mới. Không có dự đoán test cho quy tắc hạ ngưỡng. [Kết quả theo độ phủ](../results/coverage_sensitivity.csv).

{table(cl,5)}

![Ma trận ứng dụng](../figures/learning_curves/test_application_confusion.png)

Các hướng nhầm có nhiều cửa sổ nhất.

{table(mc[["actual","prediction","count","row_fraction"]],5)}

Các nhóm có nhiều lỗi nhất. Một lỗi lặp lại trong một lượt đo dài có thể thay đổi mạnh điểm theo cửa sổ.

{table(worst)}

![Điểm từng phiên](../figures/learning_curves/test_session_accuracy.png)

[Theo lớp](../results/final_test_classes.csv) · [Theo phiên](../results/final_test_sessions.csv) · [Ma trận đầy đủ](../results/final_test_confusion.csv) · [Dự đoán đã niêm phong](../evaluation/test/).
"""
    report+=f"""
## Kiểm tra độ nhạy của kết luận

Loại khỏi phép chấm các cửa sổ có quỹ đạo byte giống hoặc sát với development theo ngưỡng 1% của Phase 03, giữ nguyên dự đoán. Đây là kiểm tra trùng tín hiệu thô, không chứng minh bản ghi chung nguồn. Bảng sau là các cấu hình đã chọn.

{table(col[["id","removed","retained","removed_correct","accuracy","macro_f1"]],6)}

Gỡ từng nhóm thu khỏi phép chấm và giữ nguyên mô hình. Cột complete đếm số lần còn đủ nhãn để tính Macro F1.

{table(infl,6)}

[Kiểm tra va chạm](../results/final_test_collision_sensitivity.csv) · [Độ nhạy theo nhóm](../results/final_test_group_influence.csv).

### Phân cấp và định tuyến

Sai ở tầng đầu đảm bảo sai nhãn ứng dụng. Các lỗi còn lại đến từ mô hình con khi nhánh đúng. Phân rã từ nhãn dự đoán, không dùng nhãn thật khi suy luận.

{table(hierarchy)}

Coverage trong bảng dưới là tỷ lệ phát nhãn trên các cửa sổ đủ điều kiện. Cluster_coverage là tỷ lệ do nhánh cụm quyết định. Cụm bị từ chối có thể rơi vào RF. HDBSCAN đơn lẻ có thể trả Unknown. Noise không được gán nhãn bất thường.

{table(routes[["id","windows","routed","fallback","unknown","coverage","cluster_coverage","accepted_macro_f1"]],6)}

Chênh lệch trên cùng mẫu bằng phương án sau trừ phương án trước. Bootstrap theo nhóm ghép cặp.

{table(interesting[["baseline","alternative","improved","lost","delta_accuracy","delta_macro_f1","macro_delta_low","macro_delta_high"]],6)}

[Định tuyến](../results/final_test_routing.csv) · [Lỗi phân cấp](../results/final_test_hierarchy.csv) · [Đối chiếu ghép cặp](../results/final_test_paired.csv).

## Giới hạn và trạng thái

Đã chạy đủ lưới và kiểm tra độ nhạy trên development. Bảy ứng dụng có thật, không bổ sung Apple TV. Tín hiệu Crave còn rủi ro về nguồn. Một số ứng dụng chỉ xuất hiện ở một miền. Không có cách kiểm tra đủ bảy lớp trên một miền hoàn toàn mới hoặc qua một mốc thời gian chung. Điểm theo cửa sổ không phản ánh các khoảng rỗng hay rớt bản ghi. Việc xét nhiều ứng viên có thể làm điểm tốt nhất trên CV lạc quan. Chỉ dùng bộ ước lượng đã khóa cho các bước tiếp theo. Chưa chấp thuận đưa mô hình vào nền tảng.
"""
    commands=["ablate.py","05_preflight.py","05_collect.py","05_diagnostics.py","05_coverage.py","05_robustness.py",
              "05_explain.py","05_dev_report.py","05_lock.py","05_test.py","05_metrics.py","05_figures.py","05_report.py"]
    write(REPORT/"model_selection.md",report+env_note("05",commands,"Chạy trong thư mục thí nghiệm mới, giữ nguyên các tệp đã khóa của lần đo hiện tại."))
    names=["feature_ablation","window_size_comparison","ablation_folds","ablation_session_metrics","paired_ablation_effects",
      "common_signal_support","overfitting_analysis","generalization_results","learning_curves","learning_curves_summary",
      "validation_curves","validation_curves_summary","rf_group_shuffle","domain_diagnostics","split_sensitivity","conflict_sensitivity",
      "coverage_sensitivity","coverage_sensitivity_by_app","context_time_challenges","within_context_results","chronology_support",
      "joint_environment_support","repeated_group_folds","repeated_group_splits","repeated_group_results","single_signal_controls",
      "single_signal_thresholds","single_signal_by_class","paired_group_purge","paired_group_purge_delta","paired_group_purge_counts",
      "selection_ranking","selection_timing","locked_registry"]
    outputs=[LOCK,PLAN5,PASSFILE,*[REPORT/s for s in ["model_selection.md","pretest_decision.md","development_diagnostics.md","binary_mechanism.md"]],
       *[RESULTS/(n+".csv") for n in names],*RESULTS.glob("final_test_*.csv"),
       *[ROOT/"scripts"/s for s in commands],
       *[p for sub in [INTER5,OOF5,TESTDIR,FIG/"learning_curves",MODELS/"phase05",RESULTS/"diagnostics",RESULTS/"decisions"]
         for p in sub.glob("*") if p.is_file()]]
    finish(5,"PASS",outputs,dict(ablation=len(highest)==226,all_folds=len(data("ablation_folds"))==904,
        shared_sessions=highest.sessions.eq(86).all(),selection_before_test=record["started_utc"]>=lock["locked_utc"],
        exactly_one_cache_per_locked_model=len(record["predictions"])==len(m),sessions=len(sessions)==26*len(m),
        grouped_bootstrap=m.groups.eq(20).all(),coverage=(m.window_coverage>0).all(),
        verified_confusions=len(cm)>0,negative_controls=len(data("rf_group_shuffle"))==40,
        sensitivity=len(data("conflict_sensitivity"))==16,figures=len(list((FIG/"learning_curves").glob("*.png")))==7))
    print(table(perf,6))
if __name__=="__main__":main()
