"""Matched-signal audit only. No evaluation outcomes or truth labels."""
from common import *
from signals import *
from scipy.spatial import cKDTree
def longest_run(delta):
    return max((len(block) for block in np.split(delta,np.flatnonzero(np.diff(delta)>1)+1)),default=0)
def main():
    guard(3)
    sec={s:pd.read_parquet(DATA/f"seconds_{s}.parquet") for s in ["development","test"]}
    checks=[]
    for w in [5,10,15]:
        crop={k:matrix(v,w)[:3] for k,v in sec.items()}
        md,x,a=crop["development"]; mt,y,b=crop["test"]
        def logs(x):
            return np.where(np.isnan(x),-5,np.log1p(x*125000))
        tree=cKDTree(logs(x))
        for radius in [0.,np.log(1.01)]:
            matched=tree.query_ball_point(logs(y),radius,p=np.inf,workers=1)
            p=np.array([(i,j) for j,hits in enumerate(matched) for i in hits],dtype=int).reshape(-1,2)
            if not len(p):continue
            i,j=p.T
            dt=md.ts.to_numpy()[i]; tt=mt.ts.to_numpy()[j]
            same_rtt=np.all(np.isclose(a[i],b[j],rtol=0,atol=1e-9,equal_nan=True),axis=1)
            clusters=pd.DataFrame(dict(left=md.session_id.to_numpy()[i],right=mt.session_id.to_numpy()[j],offset=dt-tt,pos=dt//w))
            longest_match=max(longest_run(np.sort(g.pos.to_numpy())) for _,g in clusters.groupby(["left","right","offset"]))
            fullsig=int((np.all(np.isclose(x[i],y[j],rtol=0,atol=1e-12,equal_nan=True),axis=1)&same_rtt).sum())
            checks.append(dict(width_s=w,metric="exact" if radius==0 else "near_inclusive",
                   matches=len(p),dev_rows=len(set(i)),heldout_rows=len(set(j)),same_clock_slots=int((dt==tt).sum()),
                   max_consecutive_matches=longest_match,full_signature_exact=fullsig,
                   median_observed_s=np.median(np.isfinite(y[j]).sum(axis=1)),
                   identical_per_second_rtt=int(same_rtt.sum()),
                   same_UTC_day=int(((dt//86400)==(tt//86400)).sum())))
    print(pd.DataFrame(checks).to_string(index=False))
    csv("short_signal_collisions.csv",checks)
if __name__=="__main__":
    main()
