from pathlib import Path
import sys, os
P=Path(__file__).resolve().parents[1]
for folder in "configs scripts data features models results figures reports logs tests".split():
    (P/folder).mkdir(exist_ok=True)
os.environ["MPLCONFIGDIR"]=str(P/"logs")
sys.path.insert(0,str(P.parents[0]/"scripts"))
from common import *
from signals import align, compute, GROUPS, features
from records import manifest,seconds,threshold
from learners import Stage,GRID,estimator,basic_config,routing_config,ROUTES
from sklearn.metrics import f1_score,accuracy_score,confusion_matrix
from time import perf_counter
import joblib
R=P/"results"
def out(name,rows):
    pd.DataFrame(rows).to_csv(R/(name+".csv"),index=False,mode="x")
def report(name,body):
    write(P/"reports"/(name+".md"),body+"\n")
def old(name):return pd.read_csv(RESULTS/(name+".csv"))
def frame(w):return pd.read_parquet(P/"features"/f"{w}.parquet")
names=features("ABCD")+["missing_ratio"]
bw=GROUPS["A"]+GROUPS["B"]
rtt=GROUPS["C"][:-1]
density=["active_fraction","adjacent_fraction","max_gap_seconds","max_active_run_seconds","rtt_valid_seconds","missing_ratio"]
tem=[n for n in GROUPS["D"] if n not in density and n!="rtt_mean_abs_delta_ms"]
blocks={"five":GROUPS["A"],"bandwidth":bw,"rtt":rtt,"temporal":tem,"density":density,"bw_time":bw+tem,"bw_rtt":bw+rtt,"bw_time_rtt":bw+tem+rtt,"no_density":bw+tem+rtt+["rtt_mean_abs_delta_ms"],"full":names}
rf=dict(n_estimators=32,max_depth=12,min_samples_leaf=3,min_samples_split=6,max_samples=.8,max_features="sqrt",class_weight="balanced_subsample")
def fit(x,y,model="RF",params=None):
    return Stage(model,rf if params is None and model=="RF" else (params or GRID[model][0])).fit(x,y)
def score(y,p,labels=None):
    return f1_score(y,p,labels=sorted(set(y)) if labels is None else labels,average="macro",zero_division=0)
def cv(d,cols,model="RF",params=None):
    x=d[cols].to_numpy();y=d.application.to_numpy();p=np.empty(len(d),object);logs=[]
    for fold in sorted(d.cv_fold.unique()):
        tr=d.cv_fold!=fold;v=~tr
        assert not set(d.group[tr])&set(d.group[v])
        m=fit(x[tr],y[tr],model,params);p[v]=m.predict(x[v])
        logs.append(dict(fold=fold,train_f1=score(y[tr],m.predict(x[tr])),validation_f1=score(y[v],p[v]),sessions=d.session_id[v].nunique()))
    return p,logs
def versions(d,v):
    if v=="V1":return d
    if v=="V2":return d[d.split=="development"]
    return d[(d.split=="development")&~d.conflict]
def source():
    start=perf_counter();m=manifest(); inv=old("dataset_inventory"); overlaps=old("capture_overlap").dropna(subset=["exclude_superset"]).copy()
    assert len(overlaps)==10
    ids=set(overlaps.session_a)|set(overlaps.session_b)
    out("conflicting_session_pairs",overlaps.merge(inv[["session_id","file_sha256"]],left_on="session_a",right_on="session_id").merge(inv[["session_id","file_sha256"]],left_on="session_b",right_on="session_id",suffixes=("_a","_b")))
    m["conflict"]=m.session_id.isin(ids)
    for side in ["a","b"]:
        partner=overlaps["session_"+side]; other=overlaps["session_"+("b" if side=="a" else "a")]
        for a,b in zip(partner,other):
            if m.loc[m.session_id==a,"split"].iloc[0]=="excluded":
                for k in ["group","cv_fold"]:m.loc[m.session_id==a,k]=m.loc[m.session_id==b,k].iloc[0]
    out("application_session_distribution",m.groupby(["application","split"]).agg(sessions=("session_id","size"),groups=("group","nunique")).reset_index())
    assert sha(SNAP)==read(CFG/"split_lock.json")["data_sha256"]
    raw=facts(["session_id","event_time","traffic_bytes","latency_ms","seq"])
    assert len(raw)==913987 and raw.session_id.nunique()==122
    sec=seconds(raw);gaps=[]
    for sid,g in sec.groupby("session_id"):
        gap=np.diff(g.ts)-1;gaps.append(dict(session_id=sid,observed=len(g),missing=int(gap.sum()),longest=int(gap.max()),gaps=int((gap>0).sum()),null_rtt=int(g.rtt.isna().sum())))
    out("timestamp_gap_analysis",gaps)
    testgroups=set(m[m.split=="test"].group)
    m=m[~m.group.isin(testgroups)].merge(inv[["session_id","first_time"]],on="session_id");m.cv_fold=m.cv_fold.astype(int)
    for w in [30,60,5,10,15]:
        fs=[]
        for sid,g in sec[sec.session_id.isin(m.session_id)].groupby("session_id",sort=True):
            bins,x,r,_=align(g,w);n=np.isfinite(x).sum(axis=1);use=n>0
            a=np.full((len(n),31),np.nan);a[use]=compute(x[use],r[use])
            z=pd.DataFrame(a,columns=names[:-1]);z["missing_ratio"]=1-n/w;z["obs"]=n;z["session_id"]=sid;z["ts"]=bins
            z.loc[(z.mean_mbps==0),["burst_ratio","cv_mbps"]]=np.nan
            fs.append(z)
        d=pd.concat(fs).merge(m,on="session_id",validate="m:1")
        assert not set(d.group)&testgroups and not np.isinf(d[names]).any().any()
        d.to_parquet(P/"features"/f"{w}.parquet",index=False)
    print("A features seconds",perf_counter()-start,flush=True)
def policy():
    for w in [30,60,5,10,15]:
        tic=perf_counter();d=versions(frame(w),"V2").reset_index(drop=True); policies=dict(original=threshold(w),one=1,two=2,five=5,ratio10=int(np.ceil(.1*w)),ratio20=int(np.ceil(.2*w)),third=int(np.ceil(w/3)))
        rows=[];by=[];common=[];sparse=[];cache={}
        for name,n in policies.items():
            eligible=d.obs>=n;s=d[eligible]
            if n not in cache:cache[n]=cv(s,names)[0]
            p=pd.Series(cache[n],index=s.index)
            def stats(base):
                j=base.index.intersection(s.index);pred=p.loc[j];y=d.application.loc[j];correct=int((y==pred).sum());ne=(base.obs>0).sum()
                return dict(w=w,policy=name,min_obs=n,candidates=len(base),empty=len(base)-ne,nonempty=ne,eligible=len(j),predicted=len(j),correct=correct,incorrect=len(j)-correct,abstain=len(base)-len(j),window_coverage=len(j)/len(base),nonempty_coverage=len(j)/ne if ne else np.nan,signal_coverage=d.obs.loc[j].sum()/base.obs.sum() if ne else np.nan,acceptance=1 if len(j) else np.nan,accuracy=correct/len(j) if len(j) else np.nan,macro_f1=score(y,pred,sorted(base.application.unique())) if len(j) else np.nan,correct_yield=correct/len(base))
            rows.append(stats(d));common.append(stats(d[d.obs>=max(policies.values())]))
            for app,g in d.groupby("application"):by.append(dict(application=app,**stats(g)))
            for label,g in d.groupby(np.where(d.obs==0,"empty",np.where(d.obs<threshold(w),"sparse","dense"))):sparse.append(dict(stratum=label,**stats(g)))
        for prefix,data in [("observation_policy_comparison",rows),("common_population_comparison",common),("per_application_coverage",by),("sparse_window_evaluation",sparse)]:
            pd.DataFrame(data).to_csv(P/"logs"/f"{prefix}_{w}.csv",index=False,mode="x")
        print("B",w,round(perf_counter()-tic,2),flush=True)
    for prefix in ["observation_policy_comparison","common_population_comparison","per_application_coverage","sparse_window_evaluation"]:
        out(prefix,pd.concat([pd.read_csv(f) for f in (P/"logs").glob(prefix+"_*.csv")]))
if __name__=="__main__":source();policy()
