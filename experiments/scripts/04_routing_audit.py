"""Paired, descriptive routing policy contrasts. Only the development partition."""
from common import *
from signals import inputs,features
from learners import *
from records import checked_folds
from uncertainty import intervals
from sklearn.ensemble import RandomForestClassifier
from threadpoolctl import threadpool_limits
def paired(d,y,ref,pred,task,title):
    hit=(pred==y).astype(int)-(ref==y).astype(int)
    group=pd.DataFrame(dict(group=d.group,change=hit,n=1)).groupby("group")[["change","n"]].sum()
    rng=np.random.default_rng(SEED)
    weight=rng.multinomial(len(group),np.ones(len(group))/len(group),size=2000)
    boot=(weight@group.change.to_numpy())/(weight@group.n.to_numpy())
    return dict(task=task,contrast=title,windows=len(y),reference_correct=int((ref==y).sum()),new_correct=int((pred==y).sum()),
        improved=int((hit>0).sum()),lost=int((hit<0).sum()),changed=int((ref!=pred).sum()),
        affected_groups=group.change.ne(0).sum(),accuracy_delta=float(hit.mean()),
        delta_low=np.percentile(boot,2.5),delta_high=np.percentile(boot,97.5))
def main():
    guard(4)
    d=inputs(30)
    x=d[features("A")].to_numpy();y=d.category.to_numpy()
    guards={"purity":.99,"membership":.7}
    records=[]; paired_rows=[]
    base={"min_cluster_size":100,"min_samples":15,"prediction_data":True,"core_dist_n_jobs":1}
    for k,tr,va in checked_folds(d):
        rf=RandomForestClassifier(n_estimators=30,max_depth=5,random_state=SEED,n_jobs=1).fit(x[tr],y[tr])
        density=Density(base,len(tr)).fit(x[tr])
        rules=density.rules(y[tr])
        proj=density.project(x[va])
        h=choose_route(proj,rules,guards)
        fallback=rf.predict(x[va])
        conf=rf.predict_proba(x[va]).max(axis=1)
        use=h!="Unknown"; noise=proj[0]==-1
        all_rf=np.where(use,h,fallback)
        gated=np.where(noise & (conf<1),"Unknown",all_rf)
        records.append(d.iloc[va][["session_id","group","ts","cv_fold"]].assign(
            actual=y[va],RF=fallback,HDBSCAN=h,Hybrid_fallback=all_rf,Hybrid_unanimous=gated,noise=noise,cluster_route=use))
    z=pd.concat(records,ignore_index=True)
    result=[]
    for name in ["RF","HDBSCAN","Hybrid_fallback","Hybrid_unanimous"]:
        y=z.actual.to_numpy();p=z[name].to_numpy()
        accept=p!="Unknown"
        result.append(dict(policy=name,windows=len(p),coverage=accept.mean(),unknown=int((~accept).sum()),
            accepted_macro_f1=macro(y[accept],p[accept],"binary"),**measure(y,p,"binary"),**intervals(z,y,p,BINARY)))
    paired_rows.append(paired(z,y,z.Hybrid_unanimous.values,z.Hybrid_fallback.values,"binary","A30 fallback minus unanimity"))
    for task in ["binary","multiclass"]:
        a=pd.read_parquet(ROOT/"evaluation"/"phase04"/f"{task}_RF_ABCD30.parquet")
        b=pd.read_parquet(ROOT/"evaluation"/"phase04"/f"{task}_Hybrid_ABCD30.parquet")
        join=a.merge(b,on=["session_id","ts","group","cv_fold","actual"],suffixes=("_r","_h"),validate="1:1")
        assert len(join)==len(d)
        assert (join.loc[~join.routed,"prediction_h"]==join.loc[~join.routed,"prediction_r"]).all()
        paired_rows.append(paired(join,join.actual.values,join.prediction_r.values,join.prediction_h.values,task,"ABCD30 Hybrid minus RF"))
    print(pd.DataFrame(result).to_string(index=False))
    print(pd.DataFrame(paired_rows).to_string(index=False))
    csv("routing_policy_sensitivity.csv",result)
    csv("paired_routing_effect.csv",paired_rows)
    assert not (ROOT/"evaluation"/"routing_policy_oof.parquet").exists()
    z.to_parquet(ROOT/"evaluation"/"routing_policy_oof.parquet",index=False)
if __name__=="__main__":
    with threadpool_limits(1):
        main()
