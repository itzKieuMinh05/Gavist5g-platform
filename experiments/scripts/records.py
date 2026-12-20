"""Data contracts shared by the audits, fold fitting and final evaluation."""
from common import *
import math
def manifest():
    lock=read(CFG/"split_lock.json")
    assert sha(RESULTS/"split_manifest.csv")==lock["manifest_sha256"]
    assert sha(RESULTS/"inner_folds.csv")==lock["nested_sha256"]
    return pd.read_csv(RESULTS/"split_manifest.csv",keep_default_na=False)
def seconds(data):
    if data.empty:
        raise ValueError("Empty source")
    keys=["session_id","event_time"]
    s=data.groupby(keys,observed=True,sort=True).agg(
        traffic_bytes=("traffic_bytes","sum"),rtt=("latency_ms","mean"),
        n_rtt=("latency_ms","count"),n_events=("seq","size")).reset_index()
    s["ts"]=s.event_time.to_numpy(dtype="datetime64[s]").astype(np.int64)
    assert not s.duplicated(["session_id","ts"]).any()
    s["session_id"]=s.session_id.astype(str)
    return s
def threshold(w):
    return max(2, math.ceil(w/3))
def align(g,w):
    """One session. Missing seconds are NaN, including empty aligned blocks and partial edges."""
    t=g.ts.to_numpy()
    assert (np.diff(t)>0).all() and g.session_id.nunique()==1
    start=(t[0]//w)*w
    bins=np.arange(start,t[-1]+1,w,dtype=np.int64)
    size=len(bins)*w
    def expand(x):
        a=np.full(size,np.nan)
        a[t-start]=x
        return a.reshape(-1,w)
    return bins, expand(g.traffic_bytes.to_numpy()*8/1e6), expand(g.rtt.to_numpy()),expand(g.n_rtt.to_numpy())
def old_features(mbps):
    mu=np.nanmean(mbps,axis=1)
    hi=np.nanmax(mbps,axis=1)
    return np.column_stack([mu,np.nanstd(mbps,axis=1),hi,np.nanpercentile(mbps,95,axis=1),
                           np.divide(hi,mu,out=np.zeros_like(mu),where=mu>0)])
def checked_folds(frame):
    assert (frame.split=="development").all() and set(frame.cv_fold)==set(range(4))
    for k in range(4):
        train=np.flatnonzero(frame.cv_fold.to_numpy()!=k)
        val=np.flatnonzero(frame.cv_fold.to_numpy()==k)
        assert not set(frame.group.iloc[train])&set(frame.group.iloc[val])
        assert set(frame.application.iloc[train])==set(frame.application.iloc[val])==set(APPS)
        yield k,train,val
def shuffled_labels(frame,rng):
    """Permute whole session label vectors only between equally sized capture groups."""
    base=frame[["session_id","group","application"]].drop_duplicates().sort_values("session_id")
    assert base.session_id.is_unique
    out={}
    blocks={}
    for _,m in base.groupby("group"):
        blocks.setdefault(len(m),[]).append(m)
    for rows in blocks.values():
        for left,j in zip(rows,rng.permutation(len(rows))):
            out.update(zip(left.session_id,rows[j].application))
    assert sorted(out.values())==sorted(base.application)
    return frame.session_id.map(out).to_numpy()
def category(y):
    return np.where(np.isin(y,GAMES),"Gaming","Streaming")
def require_clean(x,y):
    assert not set(x.session_id)&set(y.session_id)
    assert not set(x.group)&set(y.group)
    assert set(x.application)==set(y.application)==set(APPS)
