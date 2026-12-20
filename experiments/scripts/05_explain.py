"""Explain high binary performance without touching the research holdout."""
from common import *
from ablate import *
from contrast import paired_effect
from sklearn.model_selection import StratifiedKFold
from uncertainty import intervals
def stumps():
    rows=[];stats=[];classes=[]
    for w in WIDTHS:
        d=inputs(w)
        for var in ["mean_mbps","p95_mbps","rtt_median_ms","active_fraction"]:
            x=d[[var]].to_numpy()
            y=d.category.to_numpy();oof=np.empty(len(y),dtype=object)
            for k,tr,va in checked_folds(d):
                m=DecisionTreeClassifier(max_depth=1,min_samples_leaf=15,random_state=SEED).fit(x[tr],y[tr])
                assert m.tree_.node_count==3
                oof[va]=m.predict(x[va])
                rows.append(dict(width_s=w,variable=var,fold=k,threshold=m.tree_.threshold[0],train=len(tr),validation=len(va),
                    at_or_below=m.classes_[m.tree_.value[1,0].argmax()],above=m.classes_[m.tree_.value[2,0].argmax()],
                    **measure(y[va],oof[va],"binary")))
            stats.append(dict(width_s=w,variable=var,windows=len(y),errors=(y!=oof).sum(),
                **measure(y,oof,"binary"),**intervals(d,y,oof,BINARY)))
            for app in APPS:
                use=d.application.to_numpy()==app
                q=np.percentile(x[use,0],[1,25,50,75,99])
                classes.append(dict(width_s=w,variable=var,application=app,windows=use.sum(),
                    errors=(oof[use]!=y[use]).sum(),recall=(oof[use]==y[use]).mean(),p01=q[0],p25=q[1],median=q[2],p75=q[3],p99=q[4]))
    check=pd.read_csv(RESULTS/"leakage_controls.csv").query("task=='binary' and control=='mean_stump'").iloc[0]
    assert np.isclose(check.accuracy,pd.DataFrame(stats).query("width_s==30 and variable=='mean_mbps'").accuracy.iloc[0])
    return pd.DataFrame(rows),pd.DataFrame(stats),pd.DataFrame(classes)
def purge(d):
    files=d[["session_id","group","application"]].drop_duplicates()
    parts=list(StratifiedKFold(4,shuffle=True,random_state=SEED).split(files,files.application))
    output=[];effects=[];counts=[]
    for b in ["A","ABCD"]:
        x=d[features(b)].to_numpy()
        for t in ["binary","multiclass"]:
            y=y_of(d,t)
            cfg=basic_config(t,"RF",dict(n_estimators=30,max_depth=5)) if b=="A" else conf(t,"RF")
            preds=np.empty((2,len(y)),dtype=object);risk=np.zeros(len(y),dtype=bool)
            for k,(ft,fv) in enumerate(parts):
                tr=np.flatnonzero(d.session_id.isin(files.session_id.iloc[ft]))
                va=np.flatnonzero(d.session_id.isin(files.session_id.iloc[fv]))
                related=set(d.group.iloc[tr])&set(d.group.iloc[va])
                clean=tr[~d.group.iloc[tr].isin(related)]
                assert not set(d.group.iloc[clean])&set(d.group.iloc[va]) and set(y[clean])==set(y[va])
                risk[va]=d.group.iloc[va].isin(related)
                if t=="binary" and b=="A":
                    counts.append(dict(fold=k,related_groups=len(related),validation=len(va),affected=int(risk[va].sum()),
                       original_train=len(tr),purged_train=len(clean),removed_sessions=d.session_id.iloc[tr].nunique()-d.session_id.iloc[clean].nunique()))
                for i,train in enumerate([tr,clean]):
                    preds[i,va]=estimator(cfg).fit(x[train],y[train]).predict(x[va])
            for domain,mask in [("all",np.ones(len(y),bool)),("related",risk),("unrelated",~risk)]:
                for method,p in zip(["file","same_validation_purged_train"],preds):
                    subset=sorted(set(y[mask]))
                    output.append(dict(task=t,bundle=b,mode=method,subset=domain,windows=int(mask.sum()),
                       sessions=d.session_id[mask].nunique(),classes_present=len(subset),
                       accuracy=(y[mask]==p[mask]).mean(),macro_f1_present=f1_score(y[mask],p[mask],labels=subset,average="macro",zero_division=0)))
                effects.append(dict(task=t,bundle=b,subset=domain,**paired_effect(d[mask],y[mask],preds[0,mask],preds[1,mask],sorted(set(y[mask])))))
    return pd.DataFrame(output),pd.DataFrame(effects),pd.DataFrame(counts)
def main():
    guard(5); verify_plan()
    assert not (CFG/"model_lock.json").exists()
    folds,one,classes=stumps()
    results,effects,counts=purge(inputs(30))
    csv("single_signal_controls.csv",one)
    csv("single_signal_thresholds.csv",folds)
    csv("single_signal_by_class.csv",classes)
    csv("paired_group_purge.csv",results)
    csv("paired_group_purge_delta.csv",effects)
    csv("paired_group_purge_counts.csv",counts)
    gap=effects.query("subset=='all'")[["task","bundle","improved","lost","delta_accuracy","acc_delta_low","acc_delta_high",
                 "delta_macro_f1","macro_delta_low","macro_delta_high"]]
    o=one.pivot(index="width_s",columns="variable",values="accuracy").reset_index()
    th=folds.query("variable=='mean_mbps' and width_s==30")
    assert th.at_or_below.nunique()==th.above.nunique()==1
    means=classes.query("width_s==30 and variable=='mean_mbps'")
    write(REPORT/"binary_mechanism.md",f"""# Phase 05 · Vì sao điểm nhị phân cao

Câu hỏi có hai phần. Tín hiệu có đủ mạnh để tách hai nhóm khi cách ly phiên hay không, và nếu bỏ riêng các phiên cùng nhóm khỏi train thì điểm thay đổi thế nào. Mọi phép đo ở đây dùng development. Không thể suy ra nguyên nhân của đúng một lỗi trong benchmark cũ vì thiếu danh sách phiên và dữ liệu lúc đó.

## Chỉ dùng một ngưỡng

Huấn luyện cây độ sâu 1, tối thiểu 15 mẫu mỗi lá, riêng từng biến trong từng fold. Bảng là accuracy ngoài fold gộp, bốn fold chung nhóm đã khóa. Chỉ dùng biến tại cửa sổ đang xét.

{table(o,6)}

Ở 30 giây, ngưỡng mean_mbps học trên bốn tập train nằm trong khoảng {th.threshold.min():.4f}–{th.threshold.max():.4f} Mbps. Phía thấp hơn hoặc bằng ngưỡng được dự đoán là {th.at_or_below.iloc[0]}, phía trên là {th.above.iloc[0]}. Mỗi ngưỡng chỉ được chấm trên fold ngoài tương ứng. Active_fraction còn phản ánh việc thiếu giây ghi nhận. Không thể diễn giải biến này như bằng chứng người dùng thật sự nhàn rỗi.

{table(means[["application","windows","p01","median","p99","errors","recall"]],5)}

Đơn vị ba phân vị là Mbps trung bình trên giây quan sát ở từng cửa sổ. Errors và recall ở đây xét đúng nhóm nhị phân cho từng ứng dụng. Khoảng cách lớn giữa lưu lượng game và video giải thích vì sao độ chính xác cao có thể cùng tồn tại với rủi ro leakage. [Ngưỡng từng fold](../results/single_signal_thresholds.csv) · [Bootstrap theo nhóm](../results/single_signal_controls.csv).

## Giữ nguyên cửa sổ validation, gỡ file liên quan khỏi train

Cố tình chia bốn fold phân tầng theo ứng dụng ở mức file với seed 42. Sau đó giữ nguyên validation, bỏ mọi file train chung nhóm thu với validation, huấn luyện lại. A dùng RF gốc 30 cây sâu 5. ABCD dùng RF cố định của Phase 05. Kết quả dưới đây là sau trừ trước. Khoảng phân vị 95% lấy mẫu ghép cặp theo nhóm.

{table(counts)}

{table(gap,6)}

Có {int(counts.affected.sum()):,} trong {int(counts.validation.sum()):,} cửa sổ validation có file cùng nhóm ở train trước khi loại. Nếu chênh lệch nhỏ, điều đó không hợp thức hóa cách chia bị giao nhóm. Phép thử cũng giảm lượng train và thay đổi trọng số từng nhóm. Đây là kiểm tra độ nhạy trong tập đã bỏ file YouTube chồng lấn, không phải tái dựng các cặp Crave–YouTube cũ. [Các tập con chịu ảnh hưởng](../results/paired_group_purge.csv) · [Chênh lệch ghép cặp](../results/paired_group_purge_delta.csv).
"""+env_note("05 · cơ chế",["05_explain.py"]))
    print(table(o,6));print(table(gap,6))
if __name__=="__main__":
    with threadpool_limits(1):main()
