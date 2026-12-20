from study import *
from time import perf_counter_ns
def main():
    # One in-memory group of raw rows -> aligned seconds. Lookup cost is excluded.
    ds=versions(frame(60),"V2").query("cv_fold==0 and obs>0").sample(160,random_state=42)
    raw=facts(["session_id","event_time","traffic_bytes","latency_ms"]);raw=raw[raw.session_id.isin(ds.session_id)].copy()
    raw["sec"]=raw.event_time.to_numpy("datetime64[s]").astype("int64");raw["bin"]=raw.sec//60*60
    lookup={k:g for k,g in raw.groupby(["session_id","bin"])}
    rows=[]
    for w in [10,30,60]:
        for iteration in range(6):
            for s in ds.itertuples():
                g=lookup[s.session_id,s.ts];start=perf_counter_ns()
                subset=g[g.sec<s.ts+w];sec=subset.groupby("sec").agg(total=("traffic_bytes","sum"),rtt=("latency_ms","mean"));a=np.full((1,w),np.nan);r=np.full_like(a,np.nan);idx=sec.index.to_numpy()-s.ts;a[0,idx]=sec.total*8e-6;r[0,idx]=sec.rtt
                elapsed=(perf_counter_ns()-start)/1e6
                if w==60:assert len(sec)==s.obs
                if iteration:rows.append(dict(width=w,ms=elapsed))
    z=pd.DataFrame(rows);ops=z.groupby("width").ms.agg(mean="mean",median="median",sd="std",p95=lambda x:x.quantile(.95),p99=lambda x:x.quantile(.99),samples="size").reset_index()
    out("in_memory_pipeline_overhead",ops)
    # Isolated timing of the deployed-candidate code path, including preprocessing.
    sec=pd.read_parquet(DATA/"seconds_development.parquet")
    from threadpoolctl import threadpool_limits
    lock=read(P/"configs"/"candidate_lock.json");lat=[]
    sts={n:joblib.load(P/"models"/(n+".joblib")) for n in lock["candidates"]}
    # Compare actual, observed stage order on a single anchor; use original class availability restrictions.
    for name,cfg in lock["candidates"].items():
        w=cfg["width"];indices=[names.index(n) for n in cfg["features"]]
        for idx,s in enumerate(ds.itertuples()):
            g=lookup[s.session_id,s.ts];st=perf_counter_ns()
            sec0=g[g.sec<s.ts+w].groupby("sec").agg(total=("traffic_bytes","sum"),rtt=("latency_ms","mean"))
            if len(sec0)==0:continue
            a=np.full((1,w),np.nan);r=np.full_like(a,np.nan);slots=sec0.index.to_numpy()-s.ts;a[0,slots]=sec0.total*8e-6;r[0,slots]=sec0.rtt
            if name=="fast_binary":z0=compute(a,r,"AB")
            else:
                z0=np.column_stack([compute(a,r),1-np.isfinite(a).mean(1)])[:,indices]
            if np.nanmean(a)==0:
                for n in ["burst_ratio","cv_mbps"]:
                    if n in cfg["features"]:z0[:,cfg["features"].index(n)]=np.nan
            sts[name].predict(z0);elapsed=(perf_counter_ns()-st)/1e6
            if idx>=8:lat.append(dict(model=name,width=w,cpu_local_ms=elapsed,observation_plus_local_ms=w*1000+elapsed))
    out("local_end_to_end_latency",pd.DataFrame(lat).groupby(["model","width"]).agg(samples=("cpu_local_ms","size"),local_p50_ms=("cpu_local_ms","median"),local_p95_ms=("cpu_local_ms",lambda x:x.quantile(.95)),total_p50_ms=("observation_plus_local_ms","median"),total_p95_ms=("observation_plus_local_ms",lambda x:x.quantile(.95))).reset_index())
if __name__=="__main__":main()
