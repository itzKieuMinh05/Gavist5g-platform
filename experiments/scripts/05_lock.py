"""Select by the registered development rule. Only after writing the lock may test inference start."""
from common import *
from ablate import *
from signals import matrix,compute
from time import perf_counter_ns
from functools import lru_cache

BANK5=MODELS/"phase05"
DECISIONS=RESULTS/"decisions"
LOCK=CFG/"model_lock.json"
SELECTION_TASKS={"binary":["binary"],"multiclass":["multiclass"],"hierarchical":["hierarchical"],
                 "application":["multiclass","hierarchical"]}
LEGACY="legacy_binary_RF_A30"
@lru_cache(maxsize=5)
def dev(w):
    return inputs(w)
@lru_cache(maxsize=5)
def timed_inputs(w):
    sec=pd.read_parquet(DATA/"seconds_development.parquet")
    ix,x,r,_=matrix(sec,w)
    frame=dev(w)
    assert np.array_equal(ix.ts,frame.ts) and np.array_equal(ix.session_id,frame.session_id)
    idx=np.random.default_rng(SEED).integers(0,len(x),size=(24,128))
    return [(k,x[k],r[k]) for k in idx]
def metadata_record(mid):
    if mid==LEGACY:
        r=dict(id=mid,task="binary",name="RF",bundle="A",width_s=30,features=features("A"),
               config=basic_config("binary","RF",dict(n_estimators=30,max_depth=5)),source="legacy_parameters")
    elif mid.startswith("fixed_"):
        _,task,n,suffix=mid.split("_")
        b=suffix.rstrip("0123456789");w=int(suffix[len(b):])
        assert b in PRIMARY and (task,n) in trials(b)
        r=dict(id=mid,task=task,name=n,bundle=b,width_s=w,features=features(b),config=conf(task,n),source="fixed")
    else:
        meta=read(RESULTS/"phase04"/(mid+".json"))
        r={k:meta[k] for k in ["id","task","name","bundle","width_s","features","config","artifact","sha256",
                              "fitted_n","groups","fit_full_dev_s","serialized_bytes"]}
        r["source"]="nested"
    return r
def fit(mid):
    record=DECISIONS/(mid+".json")
    if record.exists():
        r=read(record)
        assert sha(ROOT/r["artifact"])==r["sha256"] and r["config"]==metadata_record(mid)["config"]
        return r
    r=metadata_record(mid)
    d=dev(r["width_s"])
    if r["source"]!="nested":
        x=d[r["features"]].to_numpy(dtype=float)
        y=y_of(d,r["task"])
        start=perf_counter()
        m=estimator(r["config"]).fit(x,y)
        el=perf_counter()-start
        path=BANK5/(mid+".joblib")
        assert not path.exists()
        joblib.dump(m,path,compress=3)
        r.update(fitted_n=len(d),groups=d.group.nunique(),fit_full_dev_s=el,serialized_bytes=path.stat().st_size,
                 artifact=path.relative_to(ROOT).as_posix(),sha256=sha(path))
    assert r["fitted_n"]==len(d) and r["groups"]==76 and sha(ROOT/r["artifact"])==r["sha256"]
    assert r["features"]==features(r["bundle"])
    save(record,r)
    return r
def timed(r):
    file=DECISIONS/("cost_"+r["id"]+".json")
    if file.exists():
        doc=read(file)
        assert doc["sha256"]==r["sha256"]
        return doc["us_per_window"]
    m=joblib.load(ROOT/r["artifact"])
    frame=dev(r["width_s"])
    control=frame[r["features"]].to_numpy(dtype=float)
    samples=[]
    for j,(idx,x,rt) in enumerate(timed_inputs(r["width_s"])):
        start=perf_counter_ns()
        a=compute(x,rt,r["bundle"])
        p=m.predict(a)
        elapsed=perf_counter_ns()-start
        if j==0:
            assert np.allclose(a,control[idx],equal_nan=True)
            assert np.array_equal(p,m.predict(control[idx]))
        if j>=3:samples.append(elapsed/1000/len(idx))
    assert len(samples)==21
    save(file,dict(id=r["id"],sha256=r["sha256"],warmup=3,batch=128,seed=SEED,us_per_window=samples))
    return samples
def main():
    guard(5);verify_plan()
    assert not LOCK.exists() and not (ROOT/"evaluation"/"test").exists()
    for path in [BANK5,DECISIONS]:path.mkdir(exist_ok=True,parents=True)
    grid=pd.read_csv(RESULTS/"feature_ablation.csv")
    nested=pd.read_csv(RESULTS/"cv_model_comparison.csv")
    assert len(grid)==226 and len(nested)==28 and grid.session_coverage.eq(1).all()
    assert pd.read_csv(RESULTS/"cv_session_errors.csv").groupby("id").size().eq(86).all()
    candidates=pd.concat([grid.assign(policy="fixed"),nested.assign(policy="nested",eligible=True)],ignore_index=True)
    criteria=candidates.eligible & candidates.coverage.eq(1)
    assert criteria.sum()==236 and candidates.id.is_unique
    cohort=set(nested.id)|{LEGACY}|{fix_id(t,n,"A",30) for t in ["binary","multiclass"] for n in NAMES}
    selections={};costs={};measures=[];tags=[]
    for scope,tasks in SELECTION_TASKS.items():
        scope_grid=candidates.loc[criteria & candidates.task.isin(tasks)].copy()
        lead=scope_grid.val_macro_f1.max()
        good=scope_grid[scope_grid.val_macro_f1>=lead-.01]
        short=good[good.width_s==good.width_s.min()].copy()
        for mid in sorted(short.id):
            if mid not in costs:
                r=fit(mid);times=timed(r)
                costs[mid]=(np.median(times),r["serialized_bytes"])
                measures.extend(dict(id=mid,batch=128,repeat=i,us_per_window=tm) for i,tm in enumerate(times))
        short["cost"]=[costs[s][0] for s in short.id]
        short["size"]=[costs[s][1] for s in short.id]
        best=short[short.cost<=short.cost.min()*1.05].sort_values(["val_macro_f1","size","id"],ascending=[False,True,True]).iloc[0]
        winner=best.id
        selections[scope]=winner
        cohort.add(winner)
        for t,n in trials(best.bundle):
            if t==best.task or (best.task=="hierarchical" and t=="multiclass"):
                cohort.add(fix_id(t,n,best.bundle,int(best.width_s)))
        for row in scope_grid.itertuples():
            tags.append(dict(scope=scope,id=row.id,task=row.task,model=row.model,width_s=row.width_s,bundle=row.bundle,
                source=row.policy,val_macro_f1=row.val_macro_f1,sd=row.val_macro_f1_sd,gap_to_leader=lead-row.val_macro_f1,
                in_band=row.id in set(good.id),shortest_in_band=row.id in set(short.id),
                dev_us_per_window=costs[row.id][0] if row.id in set(short.id) else None,selected=winner==row.id))
        print(scope,"best",lead,"shortlisted",len(short),"chose",winner,best.val_macro_f1,best.cost,flush=True)
    entries={mid:fit(mid) for mid in sorted(cohort)}
    assert set(selections.values())<=set(entries)
    sel=pd.DataFrame(tags)
    cov=pd.read_csv(RESULTS/"development_coverage.csv").rename(columns={"window_s":"width_s"})
    sel=sel.merge(cov[["width_s","sessions","window_coverage","signal_coverage"]],on="width_s",validate="m:1")
    assert len(measures)==21*len(costs) and sel.selected.sum()==4
    csv("selection_ranking.csv",sel)
    csv("selection_timing.csv",measures)
    csv("locked_registry.csv",[{k:v for k,v in r.items() if k not in ("config","features")} for r in entries.values()])
    chosen=sel[sel.selected][["scope","id","val_macro_f1","sd","window_coverage","signal_coverage","dev_us_per_window"]]
    write(REPORT/"pretest_decision.md",f"""# Quyết định trước khi mở test

Dùng các dự đoán ngoài fold trên development. Tất cả ứng viên có đủ 86 phiên và dự đoán mọi cửa sổ đạt điều kiện. Chọn riêng từng tác vụ và chọn chung cho phân loại ứng dụng. Chỉ số xếp hạng là trung bình Macro F1 của bốn fold. Trong khoảng 0,01 so với tốt nhất, ưu tiên cửa sổ ngắn nhất rồi chi phí tính toán thấp. Trong biên 5% của chi phí thấp nhất, chọn Macro F1 cao nhất, sau đó dung lượng nhỏ hơn rồi ID. Đo chi phí trên các batch development sau refit, gồm tính đặc trưng từ giây đã căn hàng và suy luận, 3 lần làm nóng và 21 batch 128 cửa sổ.

{table(chosen,6)}

So sánh xác nhận đã định trước gồm {len(entries)} bộ ước lượng. Có 28 mô hình Phase 04, tám đối chứng A30 cố định, RF tham số gốc trên split mới, ứng viên được chọn và các đối chứng cùng điều kiện. Không dùng test chọn lại. Các cấu hình tham gia vòng tính chi phí nhưng vắng trong danh sách đã khóa sẽ không được đánh giá test.

[Quy tắc](../configs/ablation_plan.json) · [Xếp hạng đầy đủ](../results/selection_ranking.csv) · [Các mô hình đã khóa](../results/locked_registry.csv)
""")
    files=[PLAN5,CFG/"split_lock.json",RESULTS/"split_manifest.csv",RESULTS/"feature_build.csv",REPORT/"pretest_decision.md",
           REPORT/"development_diagnostics.md",REPORT/"binary_mechanism.md",
           *[RESULTS/p for p in ("selection_ranking.csv","selection_timing.csv","locked_registry.csv","feature_ablation.csv",
              "cv_model_comparison.csv","window_size_comparison.csv","generalization_results.csv","coverage_sensitivity.csv",
              "learning_curves.csv","validation_curves.csv","rf_group_shuffle.csv","conflict_sensitivity.csv",
              "repeated_group_results.csv","paired_group_purge.csv","context_time_challenges.csv","within_context_results.csv")],
           *[ROOT/"scripts"/s for s in ("ablate.py","05_lock.py","learners.py","signals.py","records.py","heldout.py",
                                        "05_test.py","05_metrics.py","contrast.py","uncertainty.py")]]
    save(LOCK,dict(locked_utc=now(),rule=read(PLAN5),selections=selections,heldout_passes=1,
        artifacts={p.relative_to(ROOT).as_posix():sha(p) for p in files},models=entries))
    print("Locked",len(entries),sha(LOCK))
if __name__=="__main__":
    with threadpool_limits(1):main()
