"""Nonselectable checks for overfit, session count, domain shift and capture ambiguity."""
from common import *
from ablate import *
from domains import evaluate_domains
from records import shuffled_labels,category
from sklearn.model_selection import StratifiedKFold
from sklearn.metrics import f1_score,balanced_accuracy_score

OUT=RESULTS/"diagnostics"
def checkpoint(name,rows):
    save(OUT/(name+".json"),dict(completed_utc=now(),manifest=sha(RESULTS/"split_manifest.csv"),rows=rows))
    print(name,len(rows),"measurements",flush=True)
def load_or_run(name,func,d):
    path=OUT/(name+".json")
    if not path.is_file():
        checkpoint(name,func(d))
    blob=read(path)
    assert blob["manifest"]==sha(RESULTS/"split_manifest.csv")
    return pd.DataFrame(blob["rows"])
def group_order(frame,rng):
    groups=frame.group.unique()
    out=[]
    for app in rng.permutation(APPS):
        g=frame.loc[frame.application==app,"group"].unique()
        if not set(out).intersection(g):
            out.append(rng.choice(g))
    out.extend(rng.permutation(sorted(set(groups)-set(out))))
    assert len(out)==len(groups)==len(set(out))
    return out
def one_fit(d,x,k,tr,va,cfg,**meta):
    assert not (set(d.group.iloc[tr])&set(d.group.iloc[va]))
    assert set(d.application.iloc[tr])==set(d.application.iloc[va])==set(APPS)
    task=cfg["task"]
    y=y_of(d,task)
    m=estimator(cfg).fit(x[tr],y[tr])
    a=measure(y[tr],m.predict(x[tr]),task)
    b=measure(y[va],m.predict(x[va]),task)
    return dict(task=task,model=cfg["name"],bundle="ABCD",width_s=30,fold=k,
        train_sessions=d.session_id.iloc[tr].nunique(),train_groups=d.group.iloc[tr].nunique(),
        train_windows=len(tr),val_windows=len(va),train_accuracy=a["accuracy"],val_accuracy=b["accuracy"],
        train_macro_f1=a["macro_f1"],val_macro_f1=b["macro_f1"],accuracy_gap=a["accuracy"]-b["accuracy"],
        f1_gap=a["macro_f1"]-b["macro_f1"],**meta)
def curves(d):
    x=d[features("ABCD")].to_numpy()
    rows=[]
    for k,tr,va in checked_folds(d):
        for r in range(2):
            order=group_order(d.iloc[tr],np.random.default_rng(SEED+10*k+r))
            for fraction in [.25,.5,.75,1.]:
                subset=order[:round(fraction*len(order))]
                idx=tr[d.group.iloc[tr].isin(subset)]
                assert len(idx)==len(tr) if fraction==1 else len(idx)<len(tr)
                for task,name in [("binary","RF"),("multiclass","RF"),("multiclass","XGBoost"),
                                  ("multiclass","LightGBM"),("hierarchical","XGBoost")]:
                    rows.append(one_fit(d,x,k,idx,va,conf(task,name),fraction=fraction,order=r,
                         included_groups="|".join(sorted(subset))))
    return rows
def validation(d):
    x=d[features("ABCD")].to_numpy()
    rows=[]
    for k,tr,va in checked_folds(d):
        for task in ["binary","multiclass"]:
            for depth in [2,4,6,8,12,18,None]:
                cfg=basic_config(task,"RF",dict(FIXED["RF"],max_depth=depth))
                rows.append(one_fit(d,x,k,tr,va,cfg,parameter="max_depth",setting=str(depth)))
            for leaf in [1,3,8,20,50,100]:
                cfg=basic_config(task,"RF",dict(FIXED["RF"],min_samples_leaf=leaf))
                rows.append(one_fit(d,x,k,tr,va,cfg,parameter="min_samples_leaf",setting=str(leaf)))
    return rows
def shuffle(d):
    x=d[features("ABCD")].to_numpy()
    rows=[];rng=np.random.default_rng(SEED+3000)
    for draw in range(20):
        aug=shuffled_labels(d,rng)
        for task in ["binary","multiclass"]:
            y=aug if task=="multiclass" else category(aug)
            p=np.empty(len(y),dtype=object)
            min_seen=len(labels(task))
            for k,tr,va in checked_folds(d):
                min_seen=min(min_seen,len(set(y[tr])))
                m=estimator(conf(task,"RF")).fit(x[tr],y[tr])
                p[va]=m.predict(x[va])
            rows.append(dict(draw=draw,task=task,model="RF",width_s=30,bundle="ABCD",windows=len(d),
               unchanged_session_fraction=d.loc[y==y_of(d,task),"session_id"].nunique()/d.session_id.nunique(),
               min_classes_seen_train=min_seen,**measure(y,p,task)))
    return rows
def split_controls(d):
    # A deliberately optimistic window split is a diagnostic and never used in the model grid.
    file=d[["session_id","application"]].drop_duplicates()
    folds=StratifiedKFold(n_splits=4,shuffle=True,random_state=SEED)
    window=list(folds.split(d,d.application))
    files=[(np.flatnonzero(d.session_id.isin(file.iloc[t].session_id)),np.flatnonzero(d.session_id.isin(file.iloc[v].session_id)))
           for t,v in folds.split(file,file.application)]
    grouped=[(tr,va) for _,tr,va in checked_folds(d)]
    rows=[]
    for mode,parts in [("random_window_unsafe",window),("by_file_only",files),("grouped",grouped)]:
        for b in ["A","ABCD"]:
            x=d[features(b)].to_numpy()
            for task in ["binary","multiclass"]:
                y=y_of(d,task);pred=np.empty(len(d),dtype=object)
                overlap=[];overlap_s=[];f=[]
                for tr,va in parts:
                    overlap.append(len(set(d.group.iloc[tr])&set(d.group.iloc[va])))
                    overlap_s.append(len(set(d.session_id.iloc[tr])&set(d.session_id.iloc[va])))
                    m=estimator(conf(task,"RF")).fit(x[tr],y[tr])
                    pred[va]=m.predict(x[va])
                    f.append(macro(y[va],pred[va],task))
                if mode=="grouped":
                    check=pd.read_parquet(OOF5/f"{b}30.parquet")[task+"_RF"]
                    assert np.array_equal(check,pred) and max(overlap)==0
                rows.append(dict(mode=mode,model="RF",bundle=b,width_s=30,task=task,windows=len(d),
                    mean_shared_groups=np.mean(overlap),mean_shared_sessions=np.mean(overlap_s),
                    mean_fold_macro_f1=np.mean(f),sd_fold_macro_f1=np.std(f,ddof=1),**measure(y,pred,task)))
    return rows
def conflict(d):
    pairs=pd.read_csv(RESULTS/"capture_overlap.csv").dropna(subset=["exclude_superset"])
    both=set(pairs.session_a)|set(pairs.session_b)
    assert len(pairs)==10 and len(both)==20 and set(d[d.session_id.isin(both)].application)=={"Crave"}
    keep=~d.session_id.isin(both).to_numpy()
    assert set(d.application[keep])==set(APPS)-{"Crave"}
    rows=[]
    for task in ["binary","multiclass"]:
        y=y_of(d,task)
        labs=sorted(set(y[keep]))
        for b in ["A","ABCD"]:
            x=d[features(b)].to_numpy()
            for name in ["RF","XGBoost"]:
                for drop in [False,True]:
                    pred=np.empty(len(d),dtype=object)
                    for k,tr,va in checked_folds(d):
                        va=va[keep[va]]
                        if drop:tr=tr[keep[tr]]
                        assert set(d.application.iloc[va])==set(APPS)-{"Crave"}
                        assert set(d.application.iloc[va])<=set(d.application.iloc[tr])
                        assert not set(d.group.iloc[tr])&set(d.group.iloc[va])
                        m=estimator(conf(task,name)).fit(x[tr],y[tr])
                        pred[va]=m.predict(x[va])
                    if not drop:
                        assert np.array_equal(pd.read_parquet(OOF5/f"{b}30.parquet")[task+"_"+name][keep],pred[keep])
                    rows.append(dict(task=task,model=name,bundle=b,width_s=30,drop_both_from_train=drop,
                        eval_applications=6,eval_sessions=d.session_id[keep].nunique(),eval_windows=keep.sum(),
                        predicted_excluded=int((pred[keep]=="Crave").sum()),accuracy=(y[keep]==pred[keep]).mean(),
                        macro_f1=f1_score(y[keep],pred[keep],labels=labs,average="macro",zero_division=0)))
    return rows
def domain_checks(d):
    rows=[]
    for b in ["A","ABCD","ABD","C_signal"]:
        for n in (["RF","XGBoost","LightGBM","Hybrid"] if b=="ABCD" else ["RF"]):
            v=evaluate_domains(d,features(b),lambda:estimator(conf("multiclass",n)),n+"_"+b+"30")
            rows.extend(v.astype(object).where(v.notna(),None).to_dict("records"))
    return rows
def curve_summary(rows,keys):
    cols=["train_sessions","train_groups","train_windows","val_windows","train_accuracy","val_accuracy",
          "accuracy_gap","train_macro_f1","val_macro_f1","f1_gap"]
    # Average the two nested group orderings in each fold first.
    base=rows.groupby(keys+["fold"],sort=False)[cols].mean().reset_index()
    levels=base.groupby(keys,sort=False)[cols].agg(["mean","std"])
    levels.columns=["_".join(i) for i in levels.columns]
    return levels.reset_index()
def main():
    guard(5);verify_plan()
    assert not (CFG/"model_lock.json").exists()
    d=inputs(30)
    studies=[("split_sensitivity",split_controls),("conflict_sensitivity",conflict),
        ("learning_curves",curves),("validation_curves",validation),("rf_group_shuffle",shuffle),
        ("domain_diagnostics",domain_checks)]
    for name,fn in studies:
        tab=load_or_run(name,fn,d)
        if not (RESULTS/(name+".csv")).exists():csv(name+".csv",tab)
        if name in ["learning_curves","validation_curves"]:
            levels=["task","model"]+(["fraction"] if name=="learning_curves" else ["parameter","setting"])
            summary=curve_summary(tab,levels)
            if not (RESULTS/(name+"_summary.csv")).exists():csv(name+"_summary.csv",summary)
            if name=="learning_curves":
                print(summary[["task","model","train_sessions_mean","val_macro_f1_mean","val_macro_f1_std"]].round(4))
        if name=="rf_group_shuffle":
            print(tab.groupby("task").macro_f1.agg(["mean","std","min","max"]))
        if name=="domain_diagnostics":
            all_rows=pd.concat([pd.read_csv(RESULTS/"domain_baseline.csv"),tab],ignore_index=True)
            assert all_rows.query("status=='evaluated'").macro_f1.notna().all()
            if not (RESULTS/"generalization_results.csv").exists():csv("generalization_results.csv",all_rows)
if __name__=="__main__":
    with threadpool_limits(1):main()
