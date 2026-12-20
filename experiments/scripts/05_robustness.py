"""Exploratory checks outside model selection. All records come from development."""
from common import *
from ablate import *
from records import checked_folds
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import f1_score
from uncertainty import intervals

def repeated(d):
    files=d[["session_id","group","application"]].drop_duplicates().sort_values("session_id")
    assert len(files)==86 and files.session_id.is_unique
    root=SEED+5000
    repeats=[];rows=[];groups=[]
    for seed in range(root,root+512):
        partitions=list(StratifiedGroupKFold(n_splits=4,shuffle=True,random_state=seed).split(files,files.application,files.group))
        if not all(set(files.application.iloc[va])==set(APPS) for _,va in partitions):continue
        assign={sid:i for i,(_,va) in enumerate(partitions) for sid in files.session_id.iloc[va]}
        group_key=sorted(tuple(sorted(set(files.group.iloc[v]))) for _,v in partitions)
        if group_key in repeats:continue
        repeats.append(group_key)
        frame=d.assign(cv_fold=d.session_id.map(assign))
        groups.append(files.assign(seed=seed,fold=files.session_id.map(assign)))
        assert frame.groupby("group").cv_fold.nunique().max()==1
        for task,name,b in [("binary","RF","A"),("binary","RF","ABCD"),("multiclass","RF","A"),
            ("multiclass","RF","ABCD"),("multiclass","XGBoost","ABCD"),("hierarchical","XGBoost","ABCD")]:
            x=frame[features(b)].to_numpy();y=y_of(frame,task)
            for k,tr,va in checked_folds(frame):
                m=estimator(conf(task,name)).fit(x[tr],y[tr])
                p=m.predict(x[va])
                rows.append(dict(seed=seed,fold=k,task=task,model=name,bundle=b,width_s=30,
                    train_sessions=frame.session_id.iloc[tr].nunique(),val_sessions=frame.session_id.iloc[va].nunique(),
                    train_groups=frame.group.iloc[tr].nunique(),val_groups=frame.group.iloc[va].nunique(),
                    val_windows=len(va),**measure(y[va],p,task)))
        print("Additional split",len(repeats),seed,flush=True)
        if len(repeats)==5:break
    assert len(repeats)==5
    results=pd.DataFrame(rows)
    av=results.groupby(["seed","task","model","bundle","width_s"],as_index=False)[["accuracy","macro_f1"]].mean()
    csv("repeated_group_splits.csv",pd.concat(groups,ignore_index=True))
    csv("repeated_group_folds.csv",results)
    csv("repeated_group_results.csv",av)
    print(av.groupby(["task","model","bundle"]).macro_f1.agg(["mean","std","min","max"]).round(4))
def challenges(d):
    files=d[["session_id","group","application","category","access_country","access_operator","connection"]].drop_duplicates()
    inv=pd.read_csv(RESULTS/"dataset_inventory.csv",parse_dates=["first_time","last_time"])
    files=files.merge(inv[["session_id","first_time","last_time"]],on="session_id",validate="1:1")
    fields=["access_country","access_operator","connection"]
    support=files.groupby(fields,as_index=False).agg(sessions=("session_id","size"),groups=("group","nunique"),
            n_apps=("application","nunique"),categories=("category","nunique"),
            streaming=("category",lambda v:int((v=="Streaming").sum())),gaming=("category",lambda v:int((v=="Gaming").sum())),
            apps=("application",lambda v:"|".join(sorted(set(v)))))
    csv("joint_environment_support.csv",support)
    matched=files.groupby(fields).category.transform("nunique")==2
    # All mixed-category environments are held out together. Drop every training sibling.
    eval_ids=set(files.session_id[matched]);blocked=set(files.group[matched])
    t=d[~d.group.isin(blocked)];v=d[d.session_id.isin(eval_ids)]
    assert not set(t.group)&set(v.group)
    assert not set(t[fields].itertuples(index=False,name=None))&set(v[fields].itertuples(index=False,name=None))
    challenges=[("unseen_joint_context",t,v)]
    dates=files.groupby("application",as_index=False).agg(first_capture=("first_time","min"),
          last_capture=("last_time","max"),earliest_finish=("last_time","min"),latest_start=("first_time","max"))
    # An all-seven strict time split requires a cutoff after all earliest finishes and no later than any latest start.
    assert dates.earliest_finish.max()>=dates.latest_start.min()
    csv("chronology_support.csv",dates)
    cutoff=pd.Timestamp("2024-08-01")
    first=files.groupby("group").first_time.min()
    last=files.groupby("group").last_time.max()
    train=d[d.group.isin(last[last<cutoff].index)]
    future=d[d.group.isin(first[first>=cutoff].index)]
    assert set(train.application)==set(APPS) and not set(train.group)&set(future.group)
    challenges.append(("before_August_vs_August_onward",train,future))
    summaries=[]
    for tag,tr,va in challenges:
        for mode in ["all_train_apps","shared_only"]:
            shared=sorted(set(tr.application)&set(va.application))
            base=tr[tr.application.isin(shared)] if mode=="shared_only" else tr
            assert set(va.application)<=set(base.application)
            for task in ["binary","multiclass"]:
                labs=sorted(set(y_of(va,task)))
                y=y_of(va,task)
                for name,b in [("RF","A"),("RF","C_signal"),("RF","ABD"),("RF","ABCD"),("XGBoost","ABCD")]:
                    m=estimator(conf(task,name)).fit(base[features(b)].to_numpy(),y_of(base,task))
                    p=m.predict(va[features(b)].to_numpy())
                    by=va.assign(ok=y==p).groupby("session_id").ok.mean()
                    summaries.append(dict(challenge=tag,mode=mode,task=task,model=name,bundle=b,width_s=30,
                        train_apps=base.application.nunique(),eval_apps="|".join(sorted(set(va.application))),
                        eval_labels="|".join(labs),train_windows=len(base),eval_windows=len(va),
                        train_sessions=base.session_id.nunique(),eval_sessions=va.session_id.nunique(),
                        train_groups=base.group.nunique(),eval_groups=va.group.nunique(),
                        out_of_eval_labels=int((~np.isin(p,labs)).sum()),accuracy=(y==p).mean(),
                        macro_f1_present=f1_score(y,p,labels=labs,average="macro",zero_division=0),
                        mean_session_accuracy=by.mean(),worst_session_accuracy=by.min()))
    csv("context_time_challenges.csv",summaries)
    print(pd.DataFrame(summaries).query("mode=='all_train_apps' and model=='RF'")[
        ["challenge","task","bundle","eval_sessions","accuracy","macro_f1_present"]].round(4).to_string(index=False))
def strata(d):
    # Train and validate separately within a single country, operator and connection.
    # Keep the registered group assignments. This test discards the easy binary boundary.
    groups=d.groupby(["access_country","access_operator","connection"],sort=True)
    rows=[]
    for field,g in groups:
        labs=sorted(g.application.unique())
        if len(labs)<2 or g.category.nunique()!=1 or g.group.nunique()<8:continue
        for name,b in [("RF","A"),("RF","C_signal"),("RF","ABD"),("RF","ABCD"),("XGBoost","ABCD")]:
            p=np.empty(len(g),dtype=object)
            x=g[features(b)].to_numpy();y=g.application.to_numpy()
            for k in sorted(g.cv_fold.unique()):
                tr=np.flatnonzero(g.cv_fold.to_numpy()!=k);va=np.flatnonzero(g.cv_fold.to_numpy()==k)
                assert set(y[tr])==set(labs) and not set(g.group.iloc[tr])&set(g.group.iloc[va])
                m=estimator(conf("multiclass",name)).fit(x[tr],y[tr])
                p[va]=m.predict(x[va])
            rows.append(dict(country=field[0],operator=field[1],connection=field[2],category=g.category.iloc[0],
                 classes="|".join(labs),n_classes=len(labs),model=name,bundle=b,width_s=30,windows=len(g),
                 sessions=g.session_id.nunique(),accuracy=(p==y).mean(),
                 macro_f1=f1_score(y,p,labels=labs,average="macro",zero_division=0),**intervals(g,y,p,labs)))
    csv("within_context_results.csv",rows)
def main():
    guard(5);verify_plan()
    assert not (CFG/"model_lock.json").exists()
    d=inputs(30)
    if not (RESULTS/"within_context_results.csv").exists():strata(d)
    if not (RESULTS/"context_time_challenges.csv").exists():challenges(d)
    if not (RESULTS/"repeated_group_results.csv").exists():repeated(d)
if __name__=="__main__":
    with threadpool_limits(1):main()
