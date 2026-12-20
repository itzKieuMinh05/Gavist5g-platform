"""Validate fixed-model OOF checkpoints, quantify coverage and matched effects."""
from common import *
from ablate import *
from contrast import paired_effect
from sklearn.metrics import f1_score
from uncertainty import intervals

def common_support():
    sec=pd.read_parquet(DATA/"seconds_development.parquet",columns=["session_id","ts"])
    positions={};keep=np.ones(len(sec),dtype=bool)
    for w in WIDTHS:
        d=inputs(w)
        index=pd.MultiIndex.from_frame(d[["session_id","ts"]])
        loc=index.get_indexer(pd.MultiIndex.from_arrays([sec.session_id,(sec.ts//w)*w]))
        keep &= loc>=0
        positions[w]=loc
    rows=[];weights={}
    for w in WIDTHS:
        d=inputs(w)
        weight=np.bincount(positions[w][keep],minlength=len(d))
        assert (weight<=d.observed_seconds.to_numpy()).all()
        weights[w]=weight
        for label,g in d.assign(common=weight).groupby("application"):
            rows.append(dict(width_s=w,label=label,windows=len(g),observed_seconds=g.observed_seconds.sum(),
                 common_seconds=g.common.sum(),sessions=g.session_id.nunique(),common_sessions=g.loc[g.common>0,"session_id"].nunique()))
    out=pd.DataFrame(rows)
    assert out.groupby("label").common_seconds.nunique().eq(1).all()
    return weights,out
def compare(frame,task,left,right):
    assert frame[left].notna().all() and frame[right].notna().all()
    return paired_effect(frame,y_of(frame,task),frame[left],frame[right],labels(task))
def main():
    guard(5); verify_plan()
    assert not (CFG/"model_lock.json").exists()
    weights,matched=common_support()
    covers=pd.read_csv(RESULTS/"development_coverage.csv").set_index("window_s")
    perclass=pd.read_csv(RESULTS/"window_coverage.csv").query("split=='development'")
    details=[];summary=[];effects=[];bysession=[]
    for w in WIDTHS:
        d=inputs(w);cover=covers.loc[w]
        assert len(d)==cover.kept and d.session_id.nunique()==cover.sessions
        cell_data={}
        for b in [b for width,b in CELLS if width==w]:
            meta=read(INTER5/f"{b}{w}.json");file=OOF5/f"{b}{w}.parquet"
            assert meta["plan_sha256"]==sha(PLAN5) and sha(file)==meta["sha256"] and meta["n"]==len(d)
            z=pd.read_parquet(file);cell_data[b]=z
            for col in ["session_id","ts","group","application","category","cv_fold"]:
                assert np.array_equal(z[col],d[col])
            det=pd.DataFrame(meta["folds"]);details.append(det)
            assert len(det)==4*len(trials(b))
            for task,name in trials(b):
                mid=fix_id(task,name,b,w);fold=det[det.id==mid]
                p=z[f"{task}_{name}"].to_numpy();y=y_of(d,task)
                assert set(p)<=set(labels(task)) and set(fold.fold)==set(range(4))
                for k,tr,va in checked_folds(d):
                    a=fold[fold.fold==k].iloc[0]
                    assert len(tr)==a.train_windows and len(va)==a.val_windows
                    assert np.isclose(a.val_macro_f1,macro(y[va],p[va],task))
                    assert np.isclose(a.val_accuracy,(y[va]==p[va]).mean())
                ss=z.assign(ok=y==p).groupby(["session_id","group","application","cv_fold"],as_index=False).agg(
                    accuracy=("ok","mean"),windows=("ts","size"))
                bysession.append(ss.assign(id=mid))
                equiv=1./d.groupby("session_id").ts.transform("size").to_numpy()
                row=dict(id=mid,task=task,model=name,width_s=w,bundle=b,features=len(features(b)),folds=4,
                    eligible=b in PRIMARY,windows=len(d),sessions=len(ss),session_coverage=len(ss)/86,
                    coverage=1.,window_coverage=cover.window_coverage,signal_coverage=cover.signal_coverage,
                    least_class_window_coverage=perclass[perclass.window_s==w].window_coverage.min(),
                    pooled_oof_accuracy=(p==y).mean(),pooled_oof_macro_f1=macro(y,p,task),
                    mean_session_accuracy=ss.accuracy.mean(),
                    session_weighted_macro_f1=f1_score(y,p,labels=labels(task),average="macro",sample_weight=equiv,zero_division=0),
                    common_seconds=int(weights[w].sum()),common_seconds_accuracy=np.average(y==p,weights=weights[w]),
                    common_seconds_macro_f1=f1_score(y,p,labels=labels(task),average="macro",sample_weight=weights[w],zero_division=0),
                    cluster_coverage=z[f"{task}_route"].mean() if name=="Hybrid" else np.nan,
                    **intervals(d,y,p,labels(task)))
                for metric in ["train_accuracy","val_accuracy","train_macro_f1","val_macro_f1","accuracy_gap","f1_gap",
                                "fit_s","predict_us_per_window"]:
                    row[metric]=fold[metric].mean()
                    row[metric+"_sd"]=fold[metric].std(ddof=1)
                summary.append(row)
        for t in ["binary","multiclass"]:
            pairs=[("A","AB"),("AB","ABC"),("ABC","ABCD"),("A","ABCD"),("C","ABC")]
            if w==30:pairs.extend([("C_signal","C"),("ABD","ABCD")])
            for name in NAMES:
                label=f"{t}_{name}"
                for left,right in pairs:
                    effects.append(dict(task=t,model=name,width_s=w,baseline=left,alternative=right,
                        **paired_effect(d,y_of(d,t),cell_data[left][label],cell_data[right][label],labels(t))))
            for b,z in cell_data.items():
                for alternative in ["Hybrid","XGBoost","LightGBM"]:
                    effects.append(dict(task=t,model=b,width_s=w,baseline="RF",alternative=alternative,
                           **compare(z,t,f"{t}_RF",f"{t}_{alternative}")))
        for name in ["XGBoost","LightGBM"]:
            effects.append(dict(task="multiclass",model=name,width_s=w,baseline="direct",alternative="hierarchical",
                   **compare(cell_data["ABCD"],"multiclass",f"multiclass_{name}",f"hierarchical_{name}")))
        print("Matched",w,len(d),int(weights[w].sum()),flush=True)
    grid=pd.DataFrame(summary).sort_values(["task","width_s","model","bundle"])
    assert len(grid)==226 and grid.id.is_unique and grid.eligible.sum()==210
    detail=pd.concat(details,ignore_index=True)
    session=pd.concat(bysession,ignore_index=True)
    assert len(session)==86*226 and len(detail)==4*226
    columns=["id","task","model","bundle","width_s","features","windows","sessions","session_coverage",
        "window_coverage","signal_coverage","least_class_window_coverage","val_accuracy","val_accuracy_sd",
        "val_macro_f1","val_macro_f1_sd","pooled_oof_macro_f1","session_weighted_macro_f1","mean_session_accuracy",
        "common_seconds","common_seconds_accuracy","common_seconds_macro_f1","predict_us_per_window"]
    csv("feature_ablation.csv",grid)
    csv("window_size_comparison.csv",grid[grid.eligible][columns].sort_values(["task","model","bundle","width_s"]))
    csv("common_signal_support.csv",matched)
    csv("paired_ablation_effects.csv",effects)
    csv("ablation_folds.csv",detail)
    csv("ablation_session_metrics.csv",session)
    orig=pd.read_csv(RESULTS/"cv_model_comparison.csv")
    orig["accuracy_gap"]=orig.train_accuracy-orig.val_accuracy
    comb=pd.concat([orig.assign(source="nested"),grid.assign(source="fixed")],ignore_index=True)
    csv("overfitting_analysis.csv",comb[["id","source","task","model","bundle","width_s","folds","windows",
        "train_accuracy","val_accuracy","val_accuracy_sd","accuracy_gap","train_macro_f1","val_macro_f1",
        "val_macro_f1_sd","f1_gap","mean_session_accuracy","coverage"]])
    print(grid[grid.eligible].sort_values("val_macro_f1",ascending=False).groupby("task").head(4)[
          ["id","val_macro_f1","val_macro_f1_sd","f1_gap","common_seconds_macro_f1"]].to_string(index=False))
if __name__=="__main__":main()
