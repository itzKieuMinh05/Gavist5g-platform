"""Run both legacy implementations, stopping before all publication or state changes."""
from common import *
import inspect
import textwrap
import functools
from unittest.mock import patch
from contextlib import closing
import importlib
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix, classification_report
from threadpoolctl import threadpool_limits
snap=importlib.import_module("01_snapshot")
sys.path.insert(0,str(REPO/"scripts"))
import benchmark_cold_path as bench
import run_cold_ml as old
sys.path.pop(0)
import hdbscan

def legacy_fit(windows,variant):
    # Execute the existing fit / predict statements verbatim, without the surrounding
    # database initialization, output loops, persisted state, or CLI.
    if variant=="production":
        src=inspect.getsource(old.run_pipeline)
        part=textwrap.dedent(src[src.index("    rng = random.Random"):src.index("    now_ts =")])
        scope={**vars(old),"windows":windows.copy()}
    else:
        src=inspect.getsource(bench.benchmark_ml_pipeline)
        part=textwrap.dedent(src[src.index("    rng = random.Random"):src.index("    def eval_model")])
        scope={**vars(bench),"windows":windows.copy(),"runs":1}
    forbidden=("conn.", "write_table(", "ensure_ai_tables(", "open(", "exec(", "STATE_FILE", ".write_")
    assert not any(word in part for word in forbidden)
    with patch.object(hdbscan,"HDBSCAN",functools.partial(hdbscan.HDBSCAN,core_dist_n_jobs=1)):
        exec(compile(part,f"<original-{variant}>","exec"),scope)
    return scope

def run_models(windows,cohort):
    scores=[]; conf=[]; routes=[]; assignments=[]; saved={}
    preds=[]
    for variant in ["benchmark","production"]:
        q=legacy_fit(windows,variant)
        if variant=="benchmark":
            fit=[q["rf_fit_ms"][0],q["hyb_fit_ms"][0]]
        else:
            fit=[1000*q["rf_fit_sec"],1000*q["hybrid_fit_sec"]]
        saved[variant]=dict(test_session_ids=sorted(q["test_sessions"]),
            validation_sessions=sorted(q["train_df"].loc[q["val_mask"],"session_id"].unique()),
            approved_rules={str(cid):rule for cid,rule in q["approved_rules"].items()})
        for split in ["train","test"]:
            frame=q[split+"_df"]
            x,y=q["x_"+split],q["y_"+split]
            t=perf_counter()
            rf=q["rf_model"].predict(x)
            rt=(perf_counter()-t)*1000
            t=perf_counter()
            hyb,r,cluster,*_=q["predict_hybrid"](x)
            ht=(perf_counter()-t)*1000
            if split=="test":
                assert (rf==q["rf_pred"]).all() and (hyb==q["hyb_pred"]).all()
            for model,out,tms,fms in zip(["RF","Hybrid"],[rf,hyb],[rt,ht],fit):
                rec=dict(cohort=cohort,variant=variant,model=model,split=split)
                keep=out!="Unknown"
                scores.append(dict(**rec,windows=len(y),sessions=frame.session_id.nunique(),
                    correct=int((y==out).sum()),accuracy=accuracy_score(y,out),
                    macro_f1=f1_score(y,out,labels=old.LABELS,average="macro",zero_division=0),
                    coverage=keep.mean(),unknown=int((~keep).sum()),fit_ms=fms,predict_ms=tms))
                cm=confusion_matrix(y,out,labels=[*old.LABELS,"Unknown"])
                for i,a in enumerate(old.LABELS):
                    for j,p in enumerate([*old.LABELS,"Unknown"]):
                        conf.append(dict(**rec,truth=a,predicted=p,windows=cm[i,j]))
            for name,n in pd.Series(r).value_counts().items():
                routes.append(dict(cohort=cohort,variant=variant,split=split,route=name,windows=n,
                    fraction=n/len(y),correct=int(((r==name)&(hyb==y)).sum())))
            preds.append(frame[["session_id","application","label_name","window_start"]].assign(
                cohort=cohort,variant=variant,split=split,rf=rf,hybrid=hyb,route=r,cluster=cluster))
    return scores,conf,routes,pd.concat(preds,ignore_index=True),saved

def main():
    assert sha(SNAP)==read(DATA/"doris_snapshot.json")["sha256"]
    path=DATA/"legacy_doris_30s.parquet"
    if not path.exists():
        with closing(snap.connect()) as conn:
            t=perf_counter()
            windows=old.load_windows_from_doris(conn)
            sec=perf_counter()-t
            assert list(map(str,snap.query(conn,snap.SIG)[0]))==list(map(str,read(DATA/"doris_snapshot.json")["signature_before"]))
        windows.to_parquet(path,index=False)
        save(DATA/"legacy_extract.json",dict(seconds=sec,windows=len(windows),source="run_cold_ml.load_windows_from_doris",sha256=sha(path)))
    windows=pd.read_parquet(path)
    print("Windows",len(windows),windows.groupby("application").size())
    assert list(OLD)==old.FEATURES and BINARY==old.LABELS
    with threadpool_limits(limits=1):
        out=run_models(windows,"current_doris")
    for f,rows in zip(["original_baseline","original_confusion","original_routing"],out[:3]):
        csv(f+".csv",rows)
    out[3].to_parquet(DATA/"legacy_predictions.parquet",index=False)
    save(CFG/"legacy_splits_and_rules.json",out[4])
    print(pd.DataFrame(out[0]).to_string(index=False))
if __name__=="__main__":
    main()
