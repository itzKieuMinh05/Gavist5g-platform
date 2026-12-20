"""Independent read-only checks on the locked outputs. No fit, predict or warehouse calls."""
from common import *
from heldout import sealed_pass,saved_prediction,LOCK,PASSFILE
from sklearn.metrics import precision_recall_fscore_support
import re

def get(name):
    return pd.read_csv(RESULTS/(name+".csv"))

def audit():
    if not __debug__:
        raise RuntimeError("Assertions must remain enabled")
    guard(8)
    lock=sealed_pass()
    orig=read(RESULTS/"reproducibility.json")
    prot=read(CFG/"protected_files.json")
    assert orig["protected_files_sha256"]==sha(CFG/"protected_files.json")
    assert orig["source_inventory_sha256"]==sha(RESULTS/"dataset_inventory.csv")
    changed=[k for k,h in prot.items() if not (REPO/k).is_file() or sha(REPO/k)!=h]
    assert not changed,changed
    src=get("dataset_inventory")
    assert len(src)==122 and src.source_rows_equal_time_length_artt.all()
    for r in src.itertuples():
        assert sha(REPO/r.source_file)==r.file_sha256,r.source_file
    snapshot=read(DATA/"doris_snapshot.json")
    split=read(CFG/"split_lock.json")
    assert split["data_sha256"]==snapshot["sha256"]==sha(SNAP)==orig["snapshot_sha256"]
    sig=snapshot["signature_before"]
    assert snapshot["signature_after"]==sig and sig[0]==sig[4]==src.events.sum()==913987
    assert sig[1]==src.traffic_bytes.sum()==370202152099
    assert split["manifest_sha256"]==sha(RESULTS/"split_manifest.csv")
    assert split["nested_sha256"]==sha(RESULTS/"inner_folds.csv")
    m=get("split_manifest")
    d=m.query("split=='development'")
    t=m.query("split=='test'")
    excluded=m.query("split=='excluded'")
    assert len(m)==m.session_id.nunique()==len(src) and set(src.session_id)==set(m.session_id)
    assert len(excluded)==10 and set(excluded.application)=={"YouTube"}
    assert (len(d),d.group.nunique(),len(t),t.group.nunique())==(86,76,26,20)
    assert not set(d.group)&set(t.group) and d.groupby("group").cv_fold.nunique().max()==1
    inner=get("inner_folds")
    for f in range(4):
        sub=inner[inner.outer_fold==f]
        assert set(d[d.cv_fold==f].application)==set(APPS)==set(t.application)
        assert set(sub.session_id)==set(d[d.cv_fold!=f].session_id) and sub.session_id.is_unique
        assert sub.groupby("group").inner_fold.nunique().max()==1 and sub.inner_fold.nunique()==3
        assert sub.groupby("inner_fold").application.nunique().min()==len(APPS)
    coverage=get("window_coverage")
    counts=coverage.groupby(["split","window_s"])[["kept","candidates","recorded_seconds","kept_seconds"]].sum()
    build=get("feature_build")
    for r in build.itertuples():
        assert r.n==counts.loc[(r.split,r.window_s),"kept"]
        assert r.sha256==sha(ROOT/"features"/f"{r.split}_{r.window_s:02d}s.parquet")
    metrics=get("final_test_metrics").set_index("id")
    per_class=get("final_test_classes")
    cm=get("final_test_confusion")
    speed=pd.concat([get(task+"_model_comparison") for task in ("binary","multiclass","hierarchical")]).set_index("id")
    bench=get("inference_benchmark")
    train=get("training_benchmark").set_index("id")
    ids=set(lock["models"])
    assert ids==set(metrics.index)==set(speed.index)==set(train.index)==set(bench.id)
    assert len(metrics)==len(train)==len(speed)==len(ids)==51
    assert len(bench)==306 and bench.disagreements.sum()==0 and bench.checked_predictions.sum()==2392920
    assert (train.threads==1).all() and (bench.threads==1).all() and (train.repeats==5).all()
    assert set(train.logical_cpu)==set(bench.logical_cpu)=={8}
    assert bench.groupby(["width_s","batch"]).workload_sha256.nunique().max()==1
    np.testing.assert_allclose(speed.loc[metrics.index,["accuracy","macro_f1","window_coverage"]],metrics[["accuracy","macro_f1","window_coverage"]])
    test_meta=t.set_index("session_id")
    for mid,rec in lock["models"].items():
        z=saved_prediction(mid)
        w=rec["width_s"]
        actual=metrics.loc[mid]
        assert not set(rec["features"])&set(split["no_predictors"])
        assert rec["fitted_n"]==counts.loc[("development",w),"kept"]==train.loc[mid,"train_windows"]
        ct=counts.loc[("test",w)]
        assert len(z)==ct.kept==actual.windows==speed.loc[mid,"windows"]
        assert set(z.session_id)==set(t.session_id) and not z.duplicated(["session_id","ts"]).any()
        for col in ("category","application","group"):
            assert (z[col]==z.session_id.map(test_meta[col])).all()
        labels=BINARY if rec["task"]=="binary" else APPS
        assert (z.actual==z["category" if labels==BINARY else "application"]).all()
        assert z.observed_seconds.min()>=max(2,int(np.ceil(w/3)))
        assert z.observed_seconds.sum()==ct.kept_seconds and actual.candidate_windows==ct.candidates
        prec,recall,f1,support=precision_recall_fscore_support(z.actual,z.prediction,labels=list(labels),zero_division=0)
        pc=per_class[per_class.id==mid].set_index("label").loc[list(labels)]
        np.testing.assert_allclose(pc[["precision","recall","f1","support"]].to_numpy(),np.column_stack((prec,recall,f1,support)),atol=1e-12)
        right=(z.actual==z.prediction)
        assert right.sum()==actual.correct and (~right).sum()==actual.errors
        np.testing.assert_allclose([actual.accuracy,actual.macro_f1,actual.balanced_accuracy,actual.weighted_f1,
                actual.window_coverage,actual.signal_coverage,actual.mean_session_accuracy],
            [right.mean(),f1.mean(),recall.mean(),np.average(f1,weights=support),ct.kept/ct.candidates,
             ct.kept_seconds/ct.recorded_seconds,right.groupby(z.session_id).mean().mean()],atol=1e-12)
        cm1=cm[cm.id==mid].set_index(["actual","prediction"])["count"]
        assert cm1.sum()==len(z)
        assert cm1[cm1>0].to_dict()==z.groupby(["actual","prediction"]).size().to_dict()
        v=bench[(bench.id==mid)&(bench.stage=="combined")].set_index("batch")
        b=speed.loc[mid]
        assert set(v.index)=={1,128} and (v.available_test_windows==len(z)).all()
        assert train.loc[mid,"model_bytes"]==(ROOT/rec["artifact"]).stat().st_size
        np.testing.assert_allclose([b.single_combined_p50_ms,b.single_combined_p95_ms,b.batch_windows_s,b.fit_mean_s,b.model_mib],
            [v.loc[1,"p50_ms"],v.loc[1,"p95_ms"],128000/v.loc[128,"mean_ms"],train.loc[mid,"mean_ms"]/1000,b.model_bytes/2**20])
    for prefix in ("fixed_multiclass_", "multiclass_"):
        suffix="ABCD60" if prefix.startswith("fixed") else "ABCD30"
        frames=[saved_prediction(prefix+model+"_"+suffix) for model in ["RF","Hybrid"]]
        assert frames[0][["session_id","ts","prediction"]].equals(frames[1][["session_id","ts","prediction"]])
    assert get("feature_ablation").shape[0]==226 and len(get("ablation_folds"))==904
    assert read(RESULTS/"literature_scope.json")["external_fits"]==0
    assert read(PASSFILE)["started_utc"]>=lock["locked_utc"]>split["frozen_utc"]
    assert orig["environment"]==environment()
    return dict(protected_files=len(prot),raw_csv=len(src),doris_events=sig[0],traffic_bytes=int(sig[1]),
                development_sessions=len(d),development_groups=d.group.nunique(),test_sessions=len(t),
                test_groups=t.group.nunique(),excluded_sessions=len(excluded),locked_models=len(ids),
                ablations=len(get("feature_ablation")),benchmark_checks=int(bench.checked_predictions.sum()),
                wrong_benchmark_predictions=int(bench.disagreements.sum()),verified_metrics=len(metrics),
                checked_class_rows=len(per_class),environment_match=True)

def check_links():
    docs=sorted(REPORT.glob("*.md"))
    if (ROOT/"README.md").exists():
        docs+=[ROOT/"README.md"]
    missing=[]
    n=0
    for doc in docs:
        for ref in re.findall(r"\]\(([^)\n]+)\)",doc.read_text(encoding="utf8")):
            if ref.startswith(("http:","https:","#")):continue
            n+=1
            if not (doc.parent/ref.split("#")[0]).resolve().exists():missing.append((doc.name,ref))
    assert not missing,missing
    return n

def verify_manifest():
    last=read(REPORT/"phase_08_check.json")
    assert last["phase"]==8 and last["status"]=="PASS" and not last["can_continue"]
    assert all(last["checks"].values())
    for rel,h in last["outputs"].items():
        assert sha(ROOT/rel)==h,rel
    manifest=read(REPORT/"run_manifest.json")
    assert manifest["artifact_count"]==len(manifest["artifacts"])
    for rel,entry in manifest["artifacts"].items():
        p=ROOT/rel
        assert sha(p)==entry["sha256"] and p.stat().st_size==entry["bytes"],rel
    assert manifest["audit"]==audit()
    print("Rechecked",len(manifest["artifacts"]),"files and",check_links(),"local references. No refitting.")
if __name__=="__main__":
    if (REPORT/"phase_08_check.json").exists():
        verify_manifest()
    else:
        print(audit(),check_links())
