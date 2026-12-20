from common import *
from charts import *
from learners import GRID,TASKS
def main():
    guard(4)
    cv=pd.read_csv(RESULTS/"cv_model_comparison.csv")
    folds=pd.read_csv(RESULTS/"cv_fold_metrics.csv")
    routing=pd.read_csv(RESULTS/"hybrid_routing.csv")
    cf=pd.read_csv(RESULTS/"hierarchical_error_propagation.csv")
    reg=pd.read_csv(RESULTS/"model_registry.csv")
    sensitivity=pd.read_csv(RESULTS/"routing_policy_sensitivity.csv")
    paired=pd.read_csv(RESULTS/"paired_routing_effect.csv")
    by_session=pd.read_csv(RESULTS/"cv_session_errors.csv")
    rf=by_session[(by_session.task=="multiclass")&(by_session.model=="RF")]
    hardest=rf.sort_values("errors",ascending=False).head(8)
    concentrated=rf.groupby("group").errors.sum().sort_values(ascending=False)
    matrix=pd.read_csv(RESULTS/"cv_confusion.csv")
    swaps=matrix.query("model=='RF' and task=='multiclass' and actual!=prediction").nlargest(6,"size")
    sums=cf.groupby("model")[["windows","gate_errors","child_errors_with_right_gate","wrong_total","oracle_correct"]].sum()
    sums["gate_cost_accuracy"]=(sums.oracle_correct-sums.windows+sums.wrong_total)/sums.windows
    assert (sums.gate_errors+sums.child_errors_with_right_gate==sums.wrong_total).all()
    assert (sums.windows==9416).all()
    assert (folds.groupby(["task","model"]).val_windows.sum()==9416).all()
    fig,axes=plt.subplots(1,3,figsize=(13,5),layout="constrained")
    pretty=["Binary category","Seven applications","Two-stage classification"]
    for j,(task,ax) in enumerate(zip(TASKS,axes)):
        d=cv[cv.task==task].set_index("model").reindex([*GRID,"Hybrid","HDBSCAN"])
        for i,(name,r) in enumerate(d.iterrows()):
            if pd.isna(r.val_macro_f1):
                ax.text(.5,i,"—",color=MUTED,ha="center")
            else:
                ax.errorbar(r.val_macro_f1,i,xerr=r.val_macro_f1_sd,color=TEAL if j==0 else BLUE if j==1 else GOLD,
                        capsize=3,marker="o",markersize=5,lw=1.4)
                ax.text(1.09,i,f"{r.val_macro_f1:.3f}",fontsize=9,va="center")
        ax.set_yticks(range(len(d)),d.index if j==0 else [])
        ax.invert_yaxis();ax.set_xticks([0,.25,.5,.75,1])
        ax.set_xlim(-.02,1.32);ax.grid(axis="x")
        ax.set_title(pretty[j],loc="left",fontsize=12)
    fig.suptitle("Predicting the application is harder than identifying the category",x=.01,ha="left",fontsize=15,weight="bold")
    fig.supxlabel("Grouped outer folds   /   Macro F1 mean ± sample SD   /   30 s, all 31 features   /   Rejections count as misses",fontsize=9,color=MUTED)
    finish_plot(fig,"validation","model_comparison")
    model_table=table(cv[["task","model","val_accuracy","val_macro_f1","val_macro_f1_sd","f1_gap","coverage"]],5)
    out=table(cv[cv.model.isin(["RF","Hybrid","HDBSCAN"])][["task","model","unknown","coverage","cluster_coverage","accepted_macro_f1"]],5)
    winner=cv[(cv.task=="multiclass")&(cv.coverage==1)].iloc[0]
    hr=cv[cv.task=="hierarchical"].iloc[0]
    txt=f"""# Phase 04 · Phân loại trực tiếp và phân cấp

**PASS**. 28 cấu hình theo họ mô hình và tác vụ được lưu, kiểm tra nạp lại và đối chiếu dự đoán. 9.416 cửa sổ từ 86 phiên development, 76 nhóm. Mỗi cửa sổ là validation đúng một lần cho mỗi họ. Kết quả dưới đây chỉ mô tả kiểm định chéo, chưa dùng test để chọn mô hình.

![So sánh nested CV](../figures/validation/model_comparison.png)

## Thiết kế

Cùng bộ ABCD 31 biến, cửa sổ 30 s. Bốn fold ngoài, ba fold trong. Mỗi họ thử hai cấu hình, Dummy một cấu hình, định tuyến ba cặp ngưỡng. Chọn Macro F1 trung bình trên validation bên trong. Fit lại bằng train ngoài. Mô hình thí nghiệm trên toàn development chọn theo trung bình 12 lượt bên trong. Điểm CV đánh giá quy trình chọn, có thể bao gồm bộ tham số khác nhau giữa fold. [Ngân sách tìm kiếm](../configs/phase04_search.json) · [Tham số refit](../configs/phase04_refits.json).

- Điền thiếu bằng trung vị trong train của từng bước. Logistic L2, KNN khoảng cách Euclid và SVM RBF được chuẩn hóa. Cây quyết định giới hạn độ sâu và số mẫu/lá. RF lấy 80% số mẫu mỗi cây với trọng số cân bằng. Không tạo thêm mẫu.
- Boosting dùng L1/L2, giới hạn độ sâu, lấy mẫu hàng và cột, tối đa 110 vòng. Dừng sớm sau 12 vòng không cải thiện theo loss chỉ trên validation trong. Dùng trung vị vòng tốt cho mỗi tầng khi fit lại, không truyền validation ngoài vào fit.
- Phân cấp dùng cùng họ ở cả ba mô hình con. Tầng một dự đoán nhóm. Hai nhánh huấn luyện riêng theo nhãn nhóm train, không nhận nhóm thật khi dự đoán. Bảng oracle dùng nhãn nhóm thật chỉ để đo tổn thất do tầng đầu trong bước phân tích.
- HDBSCAN học trên tối đa 6.000 cửa sổ train lấy ngẫu nhiên không hoàn lại, min_cluster_size 60, min_samples 10. StandardScaler, imputer và phân bố nhãn từng cụm chỉ dùng tập này. Trên validation dùng approximate_predict và xét purity/membership. Ba cặp ngưỡng lần lượt là 0,90/0,50, 0,98/0,75 và 0,995/0,90. Nhánh RF trong Hybrid dùng cấu hình RF tốt nhất của cùng fold trong và học toàn train. Khi cụm không đạt ngưỡng, Hybrid dùng RF cho mọi trường hợp. Phiên bản chỉ cụm trả Unknown. Không có ground truth bất thường để gọi noise là lỗi.
- Ở 30 giây, chỉ 6 nhóm development cho VAL và có fold chỉ còn một phiên validation thuộc lớp này. Netflix chỉ giữ 150 cửa sổ. Chưa có chuỗi độc lập dày, đa dạng thiết bị cho từng lớp, nên không huấn luyện CNN hoặc GRU. Tất cả thư viện cần cho tám họ mô hình và HDBSCAN đều cài đặt được.

## Trung bình bốn fold ngoài

{model_table}

F1_gap là Macro F1 train trừ validation. Tại 30 s, {winner.model} dẫn đầu cấu hình trực tiếp trả đủ nhãn với Macro F1 {winner.val_macro_f1:.4f} (SD {winner.val_macro_f1_sd:.4f}). Phân cấp dẫn đầu là {hr.model} với {hr.val_macro_f1:.4f}. So sánh cửa sổ và độ phủ được thực hiện ở Phase 05.

## Những phiên nào gây ra sai số

Với RF trực tiếp, nhóm {concentrated.index[0]} chiếm {concentrated.iloc[0]}/{rf.errors.sum()} lỗi ngoài fold ({concentrated.iloc[0]/rf.errors.sum():.1%}). Các phiên sau được xếp theo số cửa sổ sai, nên phiên dài có thể đứng cao hơn. Các lần nhầm giữa LOL và TFT tập trung ở một số lượt thu Global. Phân tích này chỉ dùng development.

{table(hardest[["session_id","group","cv_fold","windows","errors","accuracy"]])}

{table(swaps[["actual","prediction","size"]])}

## Khi nào cụm có ích

{out}

Coverage tính trên toàn bộ cửa sổ đã được giữ. Cluster coverage là tỷ lệ do luật cụm trả nhãn. F1 có điều kiện dùng các dự đoán được chấp nhận trên tập nhãn cố định. Với bảng dưới, chênh lệch accuracy dùng cùng các cửa sổ và bootstrap 2.000 lần cùng nhóm ở hai phía.

{table(paired,6)}

Thí nghiệm phụ cô lập điều kiện RF phải nhất trí tuyệt đối khi thuộc noise. Dùng bản A30 với 30 cây sâu 5, HDBSCAN 100/15 học toàn train từng fold, purity 0,99 và membership 0,70 cố định. Bỏ stump và duyệt validation của bản cũ để chỉ thay chính sách xử lý noise giữa hai biến thể Hybrid. Đây là kiểm tra cơ chế, không phải bản gốc.

{table(sensitivity[["policy","windows","coverage","unknown","accuracy","macro_f1","accepted_macro_f1"]],5)}

## Sai số lan truyền

{table(sums.reset_index(),5)}

Gate_cost_accuracy là accuracy oracle trừ accuracy thực, nhỏ hơn hoặc bằng tỷ lệ lỗi tầng một. Một cửa sổ đã đi sai nhánh thì không thể nhận đúng ứng dụng. Oracle không thay đổi kết quả chính.

[Registry](../results/model_registry.csv) · [Điểm từng fold](../results/cv_fold_metrics.csv) · [Theo lớp](../results/cv_class_metrics.csv) · [Dự đoán ngoài fold](../evaluation/phase04/) · [Định tuyến](../results/hybrid_routing.csv) · [Chi tiết chọn từng fold](../results/phase04/). Thời gian bước này gồm đo đơn lẻ trên train hoặc validation, chưa phải benchmark kiểm soát của Phase 06.
"""
    write(REPORT/"training_report.md",txt+env_note("04",["search.py","04_collect.py","04_routing_audit.py","04_report.py"]))
    outfiles=[REPORT/"training_report.md",CFG/"phase04_search.json",CFG/"phase04_refits.json",
       ROOT/"evaluation"/"routing_policy_oof.parquet",*sorted((FIG/"validation").glob("*"))]
    outfiles.extend(RESULTS/(c+".csv") for c in ["cv_model_comparison","cv_class_metrics","cv_session_errors","cv_confusion","cv_fold_metrics","model_registry",
                "hierarchical_error_propagation","hybrid_routing","routing_policy_sensitivity","paired_routing_effect"])
    outfiles.extend(ROOT/x for x in reg.artifact)
    outfiles.extend(ROOT/x for x in reg.oof)
    outfiles.extend(sorted((RESULTS/"phase04").glob("*.json")))
    finish(4,"PASS",outfiles,dict(n_models=len(cv)==len(reg)==28,folds=len(folds)==112,coverage=bool((cv.windows==9416).all()),
        routing=len(routing)==16,branches=len(cf)==32,paired=len(paired)==3))
if __name__=="__main__":
    main()
