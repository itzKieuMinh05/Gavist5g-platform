"""Matched validation grid, no test reads. Resume from one checkpoint per width/bundle."""
from common import *
from learners import *
from records import checked_folds,manifest
from signals import inputs,WIDTHS,features
from threadpoolctl import threadpool_limits
import gc
PRIMARY=["A","AB","C","ABC","ABCD"]
SENSITIVITY=["C_signal","ABD"]
FIXED={
    "RF":dict(GRID["RF"][1],n_estimators=60,max_depth=12,min_samples_leaf=3),
    "XGBoost":dict(GRID["XGBoost"][0],n_estimators=80,max_depth=4),
    "LightGBM":dict(GRID["LightGBM"][1],n_estimators=80,max_depth=6,num_leaves=20)}
NAMES=["RF","Hybrid","XGBoost","LightGBM"]
ROUTE=ROUTES[1]
INTER5=RESULTS/"phase05"
OOF5=ROOT/"evaluation"/"phase05"
PLAN5=CFG/"ablation_plan.json"
CELLS=[(w,b) for w in [30,15,10,5,60] for b in PRIMARY+(SENSITIVITY if w==30 else [])]
def conf(task,name):
    if name=="Hybrid":return routing_config(task,name,ROUTE,conf(task,"RF"))
    return basic_config(task,name,FIXED[name])
def fix_id(task,name,b,w):
    return f"fixed_{task}_{name}_{b}{w}"
def trials(b):
    return [(t,n) for t in ["binary","multiclass"] for n in NAMES]+(
        [("hierarchical",n) for n in ["XGBoost","LightGBM"]] if b=="ABCD" else [])
def verify_plan():
    plan=dict(primary=PRIMARY,sensitivity_30s=SENSITIVITY,widths=WIDTHS,settings=FIXED,seed=SEED,
        tasks=["binary","multiclass"],hybrid_route=ROUTE,cluster=HDB,cap=CLUSTER_CAP,
        hierarchy="XGBoost and LightGBM, ABCD at each width",
        eligibility="All primary fixed and nested CV families returning a label for every validation window and all 86 sessions. Sensitivities excluded.",
        selection_unit="separate for binary, multiclass and hierarchical, plus combined application rank across the latter two",
        ranking=["mean outer fold Macro F1 within 0.01 of best","shortest observation",
          "median feature extraction + prediction time on dev, 21 repeated batches of 128, 3 warmups, within 5% of minimum",
          "highest CV Macro F1, then smaller artifact and lexical id"],
        locked_cohort="all 28 nested ABCD30, 8 fixed A30 binary and direct controls, all matching fixed peers of selected configurations, legacy RF A30, all winners",
        folds=4,manifest_sha256=sha(RESULTS/"split_manifest.csv"),phase04_sha256=sha(REPORT/"phase_04_check.json"))
    if PLAN5.exists():assert read(PLAN5)==plan
    else:save(PLAN5,plan)
def fold(d,x,k,tr,va,b,w):
    xt=x[tr];xv=x[va]
    start=perf_counter()
    density=Density(HDB,CLUSTER_CAP).fit(xt)
    density_s=perf_counter()-start
    proj_tr=density.project(xt)
    start=perf_counter()
    proj_va=density.project(xv)
    project_s=perf_counter()-start
    rows=[];out=d.iloc[va][["session_id","ts","group","cv_fold","application","category"]].copy()
    rfs={}
    for task,name in trials(b):
        y=y_of(d,task); yt=y[tr]; yv=y[va]
        cfg=conf(task,name)
        route_rate=None
        if name=="Hybrid":
            rf,rf_s=rfs[task]
            start=perf_counter()
            rules=density.rules(yt)
            fit_s=density_s+rf_s+perf_counter()-start
            def apply(proj,mat):
                pred=choose_route(proj,rules,ROUTE)
                fallback=pred=="Unknown"
                if fallback.any():pred[fallback]=rf.predict(mat[fallback])
                return pred,~fallback
            pt,_=apply(proj_tr,xt)
            start=perf_counter()
            pv,use=apply(proj_va,xv)
            pred_s=project_s+perf_counter()-start
            assert (pv[~use]==out[f"{task}_RF"].to_numpy()[~use]).all()
            out[f"{task}_route"]=use
            route_rate=use.mean()
        else:
            start=perf_counter()
            m=estimator(cfg).fit(xt,yt)
            fit_s=perf_counter()-start
            if name=="RF":rfs[task]=(m,fit_s)
            pt=m.predict(xt)
            start=perf_counter()
            pv=m.predict(xv)
            pred_s=perf_counter()-start
        assert set(pv)<=set(labels(task))
        tm=measure(yt,pt,task);vm=measure(yv,pv,task)
        out[f"{task}_{name}"]=pv
        rows.append(dict(id=fix_id(task,name,b,w),task=task,model=name,width_s=w,bundle=b,features=len(features(b)),
            fold=k,train_windows=len(tr),val_windows=len(va),train_sessions=d.session_id.iloc[tr].nunique(),
            val_sessions=d.session_id.iloc[va].nunique(),train_groups=d.group.iloc[tr].nunique(),val_groups=d.group.iloc[va].nunique(),
            train_accuracy=tm["accuracy"],val_accuracy=vm["accuracy"],train_macro_f1=tm["macro_f1"],val_macro_f1=vm["macro_f1"],
            accuracy_gap=tm["accuracy"]-vm["accuracy"],f1_gap=tm["macro_f1"]-vm["macro_f1"],cluster_coverage=route_rate,
            fit_s=fit_s,predict_us_per_window=pred_s*1e6/len(va)))
    return rows,out
def main():
    guard(5)
    assert not (CFG/"model_lock.json").exists()
    verify_plan()
    for p in [INTER5,OOF5]:p.mkdir(exist_ok=True,parents=True)
    man=manifest()
    dev=set(man.loc[man.split=="development","session_id"])
    start=perf_counter()
    for i,(w,b) in enumerate(CELLS,1):
        path=INTER5/f"{b}{w}.json";oof=OOF5/f"{b}{w}.parquet"
        if path.exists():
            saved=read(path)
            assert sha(oof)==saved["sha256"] and sha(PLAN5)==saved["plan_sha256"]
            continue
        d=inputs(w)
        assert set(d.session_id)==dev and len(dev)==86
        x=d[features(b)].to_numpy(dtype=float)
        rows=[];pred=[]
        for k,tr,va in checked_folds(d):
            detail,p=fold(d,x,k,tr,va,b,w)
            rows.extend(detail);pred.append(p)
        z=pd.concat(pred).sort_index()
        assert z.index.equals(d.index) and len(rows)==4*len(trials(b)) and not oof.exists()
        z.to_parquet(oof,index=False,compression="zstd")
        save(path,dict(window=w,bundle=b,n=len(z),plan_sha256=sha(PLAN5),sha256=sha(oof),folds=rows))
        scores=pd.DataFrame(rows).groupby(["task","model"]).val_macro_f1.mean().round(5)
        print(f"{i}/{len(CELLS)} {b}{w} ({perf_counter()-start:.0f}s)",scores.to_dict(),flush=True)
        gc.collect()
if __name__=="__main__":
    with threadpool_limits(1):main()
