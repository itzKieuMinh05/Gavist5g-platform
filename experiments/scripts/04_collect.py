"""Assemble the nested-CV study only once every checkpoint passes consistency checks."""
from common import *
from search import *
from sklearn.metrics import precision_recall_fscore_support
from uncertainty import intervals

def main():
    guard(4)
    d=inputs(30)
    reg=[];summary=[];outer=[];routes=[];hier=[];choice={};per_class=[]
    by_session=[]; confusion=[]
    expected={model_id(task,name) for task in TASKS for name in list(GRID)+(["Hybrid","HDBSCAN"] if task!="hierarchical" else [])}
    assert {p.stem for p in INTER.glob("*.json")}==expected
    for mid in sorted(expected):
        meta=read(INTER/(mid+".json"))
        task=meta["task"]; name=meta["name"]
        assert len(meta["outer"])==4 and len(meta["inner"])==12*len(GRID.get(name,ROUTES))
        assert sha(ROOT/meta["artifact"])==meta["sha256"]
        assert sha(ROOT/meta["oof"])==meta["oof_sha256"]
        z=pd.read_parquet(ROOT/meta["oof"])
        full=z.merge(d[["session_id","ts","group","cv_fold","application","category"]],
              on=["session_id","ts","group","cv_fold"],how="inner",validate="1:1")
        assert len(full)==len(d)==meta["fitted_n"] and np.array_equal(full.actual,y_of(full,task))
        y=full.actual.to_numpy();p=full.prediction.to_numpy()
        folds_df=pd.DataFrame(meta["outer"])
        assert set(folds_df.fold)==set(range(4))
        for fold in meta["outer"]:
            val=z[z.cv_fold==fold["fold"]]
            assert len(val)==fold["val_windows"] and np.isclose(macro(val.actual,val.prediction,task),fold["val_macro_f1"])
            outer.append({**fold,"config":json.dumps(fold["config"],sort_keys=True)})
        for ro in meta["routing"]:
            routes.append({k:v for k,v in ro.items() if k!="fit_purities"})
        hier.extend(meta["errors"])
        choice[mid]=meta["config"]
        reg.append({k:meta[k] for k in ["id","task","name","bundle","width_s","fitted_n","groups","fit_full_dev_s",
                    "serialized_bytes","artifact","sha256","oof","oof_sha256"]})
        seen=p!="Unknown"
        row=dict(id=mid,task=task,model=name,width_s=30,bundle="ABCD",windows=len(y),folds=4,
            train_accuracy=folds_df.train_accuracy.mean(),train_macro_f1=folds_df.train_macro_f1.mean(),
            val_accuracy=folds_df.val_accuracy.mean(),val_accuracy_sd=folds_df.val_accuracy.std(ddof=1),
            val_macro_f1=folds_df.val_macro_f1.mean(),val_macro_f1_sd=folds_df.val_macro_f1.std(ddof=1),
            f1_gap=folds_df.gap.mean(),pooled_oof_accuracy=(y==p).mean(),pooled_oof_macro_f1=macro(y,p,task),
            mean_session_accuracy=full.assign(ok=(y==p)).groupby("session_id").ok.mean().mean(),
            coverage=seen.mean(),accepted_macro_f1=macro(y[seen],p[seen],task) if seen.any() else None,
            cluster_coverage=z.routed.mean() if "routed" in z else np.nan,unknown=int((~seen).sum()),
            fit_mean_s=folds_df.fit_s.mean(),predict_us_per_window=folds_df.us_per_window.mean(),
            **intervals(full,y,p,labels(task)))
        assert np.isclose(row["pooled_oof_macro_f1"],meta["pooled"]["macro_f1"])
        summary.append(row)
        breakdown=full.assign(errors=y!=p,unknown=p=="Unknown").groupby(
            ["session_id","group","cv_fold","actual"],as_index=False).agg(
            windows=("ts","size"),errors=("errors","sum"),unknown=("unknown","sum"))
        assert len(breakdown)==86
        breakdown["accuracy"]=1-breakdown.errors/breakdown.windows
        by_session.append(breakdown.assign(id=mid,model=name,task=task))
        confusion.append(full.groupby(["actual","prediction"],as_index=False).size().assign(id=mid,model=name,task=task))
        precision,recall,f1,count=precision_recall_fscore_support(y,p,labels=labels(task),zero_division=0)
        for label,pr,r,f,n in zip(labels(task),precision,recall,f1,count):
            per_class.append(dict(id=mid,task=task,model=name,label=label,precision=pr,recall=r,f1=f,support=n))
        model=joblib.load(ROOT/meta["artifact"])
        probe=d.iloc[:3][features("ABCD")].to_numpy(dtype=float)
        assert set(model.predict(probe)).issubset(set(labels(task))|{"Unknown"})
    comp=pd.DataFrame(summary).sort_values(["task","val_macro_f1"],ascending=[True,False])
    assert len(comp)==28 and len(outer)==112 and len(routes)==16 and len(hier)==32
    csv("model_registry.csv",reg)
    csv("cv_fold_metrics.csv",outer)
    csv("cv_model_comparison.csv",comp)
    csv("cv_class_metrics.csv",per_class)
    csv("cv_session_errors.csv",pd.concat(by_session,ignore_index=True))
    csv("cv_confusion.csv",pd.concat(confusion,ignore_index=True))
    csv("hybrid_routing.csv",routes)
    csv("hierarchical_error_propagation.csv",hier)
    save(CFG/"phase04_refits.json",choice)
    print(comp[["task","model","val_accuracy","val_macro_f1","val_macro_f1_sd","f1_gap","coverage","cluster_coverage"]].to_string(index=False))
if __name__=="__main__":
    main()
