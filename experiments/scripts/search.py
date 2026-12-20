"""Nested development search. The data loader rejects non-development rows."""
from common import *
from signals import features,inputs
from records import checked_folds
from learners import *
from threadpoolctl import threadpool_limits
from statistics import median
import gc

INTER=RESULTS/"phase04"
CVDIR=ROOT/"evaluation"/"phase04"
BANK=MODELS/"phase04"
SEARCH=CFG/"phase04_search.json"
def folds(d):
    nested=pd.read_csv(RESULTS/"inner_folds.csv")
    for k,tr,va in checked_folds(d):
        g=nested[nested.outer_fold==k].set_index("session_id")
        part=d.session_id.map(g.inner_fold).to_numpy()
        assert np.isnan(part[va]).all() and np.isfinite(part[tr]).all()
        inner=[]
        for j in range(3):
            a,b=tr[part[tr]!=j],tr[part[tr]==j]
            assert len(a)+len(b)==len(tr) and not set(d.group.iloc[a])&set(d.group.iloc[b])
            assert set(d.application.iloc[a])==set(d.application.iloc[b])==set(APPS)
            inner.append((a,b))
        yield k,tr,va,inner
def pick(scores,task,name,configs,rf_config=None):
    index=max(range(len(configs)),key=lambda i:np.mean([s["macro_f1"] for s in scores if s["candidate"]==i]))
    if name in ["Hybrid","HDBSCAN"]:
        return routing_config(task,name,configs[index],rf_config)
    chosen=[s for s in scores if s["candidate"]==index]
    steps={key:round(median(s["rounds"][key] for s in chosen)) for key in chosen[0]["rounds"]}
    return basic_config(task,name,configs[index],steps)
def inner_basic(x,y,task,name,inner,outer):
    scores=[]
    for j,(a,b) in enumerate(inner):
        for idx,p in enumerate(GRID[name]):
            t=perf_counter()
            model=TreeOfModels(basic_config(task,name,p)).fit(x[a],y[a],validation=(x[b],y[b]))
            prediction=model.predict(x[b])
            scores.append(dict(outer=outer,inner=j,candidate=idx,macro_f1=macro(y[b],prediction,task),
                            rounds=model.rounds,fit_and_predict_s=perf_counter()-t,n_fit=len(a),n_valid=len(b)))
    return scores
def inner_density(x,y,task,inner,outer,rf_config):
    scores={"Hybrid":[],"HDBSCAN":[]}
    for j,(a,b) in enumerate(inner):
        t=perf_counter()
        z=Density(HDB,CLUSTER_CAP).fit(x[a])
        rules=z.rules(y[a])
        project=z.project(x[b])
        rf=TreeOfModels(rf_config).fit(x[a],y[a]).predict(x[b])
        sec=perf_counter()-t
        for idx,route in enumerate(ROUTES):
            h=choose_route(project,rules,route)
            for name in scores:
                p=h if name=="HDBSCAN" else np.where(h=="Unknown",rf,h)
                scores[name].append(dict(outer=outer,inner=j,candidate=idx,macro_f1=macro(y[b],p,task),
                    rounds={},shared_geometry_and_rf_s=sec,n_fit=len(a),n_valid=len(b),
                    cluster_coverage=float(np.mean(h!="Unknown"))))
    return scores
def outer_fit(d,x,y,k,tr,va,cfg):
    task,name=cfg["task"],cfg["name"]
    t=perf_counter()
    model=estimator(cfg).fit(x[tr],y[tr])
    fit=perf_counter()-t
    train=measure(y[tr],model.predict(x[tr]),task)
    ro=None; he=None
    t=perf_counter()
    if name in ["Hybrid","HDBSCAN"]:
        p,used,cl,st=model.routed(x[va])
    else:
        p=model.predict(x[va])
    infer=perf_counter()-t
    test=measure(y[va],p,task)
    key=dict(task=task,model=name,fold=k)
    rec=dict(**key,train_windows=len(tr),val_windows=len(va),train_groups=d.group.iloc[tr].nunique(),val_groups=d.group.iloc[va].nunique(),
         fit_s=fit,predict_ms=1000*infer,us_per_window=1e6*infer/len(va),train_accuracy=train["accuracy"],train_macro_f1=train["macro_f1"],
         val_accuracy=test["accuracy"],val_macro_f1=test["macro_f1"],gap=train["macro_f1"]-test["macro_f1"],config=cfg)
    pred=d.iloc[va][["session_id","ts","group","cv_fold"]].copy()
    pred["actual"]=y[va]; pred["prediction"]=p
    if name in ["Hybrid","HDBSCAN"]:
        pred["routed"]=used;pred["cluster"]=cl;pred["membership"]=st
        ro=dict(**key,**cfg["route"],**route_metrics(y[va],p,used,task),clusters=len(model.rules),
                fit_sample=len(model.density.rows),noise=int((cl==-1).sum()),windows=len(p),
                fit_purities=model.rules)
    if task=="hierarchical":
        he=dict(**key,**model.errors(x[va],y[va],p))
        assert he["gate_errors"]+he["child_errors_with_right_gate"]==he["wrong_total"]
        pred["gate_prediction"]=category(p)
    return rec,pred,ro,he
def model_id(task,name):
    return f"{task}_{name}_ABCD30"
def persist(d,x,y,task,name,details,predictions,full_config):
    mid=model_id(task,name)
    predfile=CVDIR/(mid+".parquet")
    pred=pd.concat(predictions,ignore_index=True)
    assert len(pred)==len(d) and not pred.duplicated(["session_id","ts"]).any()
    assert set(pred.session_id)==set(d.session_id)
    score=measure(pred.actual.to_numpy(),pred.prediction.to_numpy(),task)
    model_path=BANK/(mid+".joblib")
    t=perf_counter()
    model=estimator(full_config).fit(x,y)
    fit_s=perf_counter()-t
    assert not model_path.exists() and not predfile.exists()
    joblib.dump(model,model_path,compress=3)
    del model
    pred.to_parquet(predfile,index=False,compression="zstd")
    summary=dict(id=mid,task=task,name=name,bundle="ABCD",width_s=30,features=features("ABCD"),
                 fitted_n=len(d),groups=d.group.nunique(),fit_full_dev_s=fit_s,serialized_bytes=model_path.stat().st_size,
                 artifact=model_path.relative_to(ROOT).as_posix(),sha256=sha(model_path),
                 oof=predfile.relative_to(ROOT).as_posix(),oof_sha256=sha(predfile),pooled=score,config=full_config,**details)
    save(INTER/(mid+".json"),summary)
    print(mid,"nested Macro F1",round(np.mean([r["val_macro_f1"] for r in details["outer"]]),5),
          "pooled acc",round(score["accuracy"],5),"fit(s)",round(fit_s,3),flush=True)
def run_basic(d,x,y,task,name):
    rows=[]; preds=[]; errors=[]; scores=[]
    for k,tr,va,inner in folds(d):
        shard=inner_basic(x,y,task,name,inner,k)
        cfg=pick(shard,task,name,GRID[name])
        record,pred,_,err=outer_fit(d,x,y,k,tr,va,cfg)
        rows.append(record);preds.append(pred);scores.extend(shard)
        if err:errors.append(err)
    cfg=pick(scores,task,name,GRID[name])
    persist(d,x,y,task,name,dict(outer=rows,inner=scores,errors=errors,routing=[]),preds,cfg)
def run_routes(d,x,y,task):
    rf=read(INTER/(model_id(task,"RF")+".json"))
    stats={k:dict(outer=[],inner=[],errors=[],routing=[]) for k in ["Hybrid","HDBSCAN"]}
    preds={k:[] for k in stats}
    for k,tr,va,inner in folds(d):
        rfc=rf["outer"][k]["config"]
        assert rf["outer"][k]["fold"]==k
        both=inner_density(x,y,task,inner,k,rfc)
        for name,detail in stats.items():
            if (INTER/(model_id(task,name)+".json")).exists():continue
            cfg=pick(both[name],task,name,ROUTES,rfc)
            row,pred,ro,_=outer_fit(d,x,y,k,tr,va,cfg)
            detail["outer"].append(row);detail["inner"].extend(both[name]);detail["routing"].append(ro)
            preds[name].append(pred)
        print(task,"routing fold",k,"complete",flush=True)
    for name,detail in stats.items():
        if (INTER/(model_id(task,name)+".json")).exists():continue
        cfg=pick(detail["inner"],task,name,ROUTES,rf["config"])
        persist(d,x,y,task,name,detail,preds[name],cfg)
def main():
    guard(4)
    for p in [INTER,CVDIR,BANK]:p.mkdir(exist_ok=True,parents=True)
    plan=dict(grid=GRID,route_grid=ROUTES,hdbscan=HDB,cluster_cap=CLUSTER_CAP,seed=SEED,threads=1,
         outer_folds=4,inner_folds=3,objective="mean inner validation Macro F1; earliest candidate wins exact ties",
         fit_final="use pooled inner results, per-stage median of chosen boosting rounds",
         early_stopping_rounds=12,early_stopping_data="inner validation only",feature_set="ABCD",window_seconds=30,
         task_names=list(TASKS),split_sha256=sha(RESULTS/"split_manifest.csv"))
    if SEARCH.exists():assert read(SEARCH)==plan
    else:save(SEARCH,plan)
    d=inputs(30)
    x=d[features("ABCD")].to_numpy(dtype=float)
    with threadpool_limits(1):
        for task in TASKS:
            y=y_of(d,task)
            for name in GRID:
                p=INTER/(model_id(task,name)+".json")
                if p.exists():
                    row=read(p)
                    assert sha(ROOT/row["artifact"])==row["sha256"] and sha(ROOT/row["oof"])==row["oof_sha256"]
                    continue
                run_basic(d,x,y,task,name)
                gc.collect()
            if task!="hierarchical" and not all((INTER/(model_id(task,n)+".json")).exists() for n in ["Hybrid","HDBSCAN"]):
                run_routes(d,x,y,task)
if __name__=="__main__":
    main()
