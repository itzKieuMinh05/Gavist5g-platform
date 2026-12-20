from progressive import *
from time import perf_counter_ns
def main():
    sec=pd.read_parquet(DATA/"seconds_development.parquet");m=manifest().set_index("session_id");obs=[];apps=[];fold=[]
    for sid,g in sec.groupby("session_id",sort=True):
        _,x,_,_=align(g,60);x=x[np.isfinite(x).any(1)];obs.extend(x);apps.extend([m.loc[sid,"application"]]*len(x));fold.extend([int(m.loc[sid,"cv_fold"])]*len(x))
    obs=np.array(obs);apps=np.array(apps);fold=np.array(fold);models={}
    cols=[names.index(n) for n in blocks["bw_time"]]
    def extract(a):return compute(a,np.full_like(a,np.nan))[:,cols]
    plan=[(10,"binary"),(10,"multi"),(30,"multi"),(60,"multi")]
    for w,task in plan:
        a=obs[:,:w];valid=np.isfinite(a).any(1);train=valid&(fold>=2);cal=valid&(fold==1);y=category(apps) if task=="binary" else apps
        mod=fit(extract(a[train]),y[train]);models[w,task]=mod,calibrate(mod,extract(a[cal]),y[cal])
    def stage(a,w,task):
        v=a[:,:w]
        if not np.isfinite(v).any():return "Unknown",0
        mod,iso=models[w,task];p,c=item(mod,extract(v));return p[0],iso.predict(c)[0]
    ix=np.random.default_rng(42).choice(np.flatnonzero(fold==0),145,replace=False);pred=res=pd.read_csv(R/"adaptive_decisions.csv");fold0=np.flatnonzero(fold==0);rows=[]
    expected={k:pred[(pred.fold==0)&(pred.strategy==k)].prediction.to_numpy() for k in ["adaptive","fixed10","fixed30","fixed60"]}
    for j,i in enumerate(ix):
        a=obs[i:i+1]
        for key in np.random.default_rng(42+j).permutation(list(expected)):
            st=perf_counter_ns()
            if key=="adaptive":
                stage(a,10,"binary");p,c=stage(a,30,"multi");w=30
                if c<.9:p,_=stage(a,60,"multi");w=60
            else:
                w=int(key[5:]);p,_=stage(a,w,"multi")
            ms=(perf_counter_ns()-st)/1e6
            assert expected[key][np.searchsorted(fold0,i)]==p
            if j>=5:rows.append(dict(strategy=key,compute=ms,total=w*1000+ms))
    z=pd.DataFrame(rows);out("adaptive_computational_latency",z.groupby("strategy").agg(n=("compute","size"),mean_ms=("compute","mean"),sd_ms=("compute","std"),p50_ms=("compute","median"),p95_ms=("compute",lambda x:x.quantile(.95)),combined_observation_compute_p95_ms=("total",lambda x:x.quantile(.95))).reset_index())
if __name__=="__main__":main()
