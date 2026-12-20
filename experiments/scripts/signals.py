"""Vectorized signal features. No label, absolute timestamp, ID or dataset metadata inputs."""
from common import *
from records import align,threshold,manifest
GROUPS={
 "A":list(OLD),
 "B":["median_mbps","min_mbps","p10_mbps","p25_mbps","p75_mbps","p90_mbps",
      "iqr_mbps","cv_mbps","observed_zero_ratio"],
 "C":["rtt_mean_ms","rtt_median_ms","rtt_std_ms","rtt_min_ms","rtt_max_ms","rtt_p95_ms","rtt_valid_seconds"],
 "D":["mean_abs_delta_mbps","std_delta_mbps","p95_abs_delta_mbps","burst_fraction","active_fraction",
      "adjacent_fraction","max_gap_seconds","max_active_run_seconds","switch_fraction","rtt_mean_abs_delta_ms"]
}
BUNDLES={"A":GROUPS["A"],"AB":GROUPS["A"]+GROUPS["B"],"C":GROUPS["C"],
 "C_signal":GROUPS["C"][:-1],"ABC":sum([GROUPS[k] for k in "ABC"],[]),
 "ABD":GROUPS["A"]+GROUPS["B"]+GROUPS["D"][:-1],
 "ABCD":sum(GROUPS.values(),[])}
WIDTHS=[5,10,15,30,60]
def features(bundle):
    return list(BUNDLES[bundle])
def quantiles(x,qs):
    # Row-wise linear interpolation on finite observed seconds, matching NumPy.
    vals=np.sort(x,axis=1)
    n=np.isfinite(vals).sum(axis=1)
    pos=np.maximum(n[:,None]-1,0)*np.asarray(qs)
    a=pos.astype(np.int64)
    b=np.minimum(a+1,np.maximum(n[:,None]-1,0))
    lo=np.take_along_axis(vals,a,axis=1)
    hi=np.take_along_axis(vals,b,axis=1)
    return (lo+(pos-a)*(hi-lo)).T
def longest(mask):
    idx=np.arange(1,mask.shape[1]+1)
    return np.max(idx-np.maximum.accumulate(np.where(mask,0,idx),axis=1),axis=1)
def ratio(a,b,empty=0.0):
    return np.divide(a,b,out=np.full(len(a),empty,dtype=float),where=b>0)
def compute(x,rtt,bundle="ABCD"):
    """Each row is an aligned W-second block. NaN denotes no observation."""
    names=features(bundle)
    data={}
    if not len(x):
        return np.empty((0,len(names)))
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore",message="Mean of empty slice|All-NaN slice encountered|Degrees of freedom <= 0 for slice")
        if "A" in bundle:
            mu=np.nanmean(x,axis=1); sd=np.nanstd(x,axis=1)
            hi=np.nanmax(x,axis=1)
            pct=quantiles(x,[.95,.1,.25,.5,.75,.9] if "B" in bundle else [.95])
            data.update(zip(GROUPS["A"],[mu,sd,hi,pct[0],ratio(hi,mu)]))
            if "B" in bundle:
                _,p10,p25,p50,p75,p90=pct
                data.update(zip(GROUPS["B"],[p50,np.nanmin(x,axis=1),p10,p25,p75,p90,p75-p25,
                    ratio(sd,mu),ratio((x==0).sum(axis=1),np.isfinite(x).sum(axis=1))]))
        if "C" in bundle:
            median,high=quantiles(rtt,[.5,.95])
            data.update(zip(GROUPS["C"],[np.nanmean(rtt,axis=1),median,np.nanstd(rtt,axis=1),
                np.nanmin(rtt,axis=1),np.nanmax(rtt,axis=1),high,np.isfinite(rtt).sum(axis=1)]))
        if "D" in bundle:
            diff=np.diff(x,axis=1)
            adj=np.isfinite(diff)
            active=x>0
            seen=np.isfinite(x)
            high=x>(2*p50[:,None])
            switches=(high[:,1:]!=high[:,:-1])&adj
            temporal=[np.nanmean(np.abs(diff),axis=1),np.nanstd(diff,axis=1),
                quantiles(np.abs(diff),[.95])[0],ratio(high.sum(axis=1),seen.sum(axis=1)),
                active.mean(axis=1),adj.mean(axis=1),longest(~seen),longest(active),
                ratio(switches.sum(axis=1),adj.sum(axis=1),np.nan)]
            if "C" in bundle:
                temporal.append(np.nanmean(np.abs(np.diff(rtt,axis=1)),axis=1))
            data.update(zip(GROUPS["D"],temporal))
    return np.column_stack([data[n] for n in names])
def matrix(sec,w):
    rows=[]; rtts=[]; meta=[]; stats=[]
    for sid,g in sec.groupby("session_id",sort=True,observed=True):
        bins,x,r,_=align(g,w)
        obs=np.isfinite(x).sum(axis=1)
        keep=obs>=threshold(w)
        meta.extend((sid,int(t),int(o)) for t,o in zip(bins[keep],obs[keep]))
        stats.append(dict(session_id=sid,window_s=w,min_observations=threshold(w),candidates=len(bins),
             kept=keep.sum(),dropped=(~keep).sum(),empty=int((obs==0).sum()),
             observed_seconds=int(obs.sum()),retained_seconds=int(obs[keep].sum()),
             missing_slots=len(bins)*w-int(obs.sum()),edge_slots=len(bins)*w-int(g.ts.max()-g.ts.min()+1)))
        rows.append(x[keep]); rtts.append(r[keep])
    m=pd.DataFrame(meta,columns=["session_id","ts","observed_seconds"])
    return m,np.vstack(rows),np.vstack(rtts),pd.DataFrame(stats)
def inputs(w,split="development"):
    assert split in ["development","test"]
    if split=="test":
        assert (CFG/"model_lock.json").exists(),"Held-out features are sealed until model lock"
    file=ROOT/"features"/f"{split}_{w:02d}s.parquet"
    v=pd.read_parquet(file)
    assert set(v.split)=={split} and not v.duplicated(["session_id","ts"]).any()
    return v
