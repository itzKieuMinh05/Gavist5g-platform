from common import *
from records import *
from signals import *
from scipy.spatial import cKDTree

def make():
    guard(3)
    m=manifest()
    meta=[]; timings=[]; audit=[]; missing=[]; groups=[]
    sec={s:pd.read_parquet(DATA/f"seconds_{s}.parquet") for s in ["development","test"]}
    inv=pd.read_csv(RESULTS/"dataset_inventory.csv")
    for w in WIDTHS:
        signals={}
        for split,s in sec.items():
            t=perf_counter()
            ix,x,r,stats=matrix(s,w)
            blind=np.where(np.isnan(x),-5,np.log1p(x*125000))
            signals[split]=blind
            meta.append(stats.merge(m,how="left",on="session_id",validate="1:1"))
            frame=ix.merge(m,how="left",on="session_id",validate="m:1")
            assert (frame.split==split).all()
            t1=perf_counter()
            features_all=compute(x,r)
            dt=perf_counter()-t1
            assert np.allclose(features_all[:,:5],old_features(x),atol=1e-10,rtol=1e-10)
            assert not np.isinf(features_all).any()
            assert not frame.duplicated(["session_id","ts"]).any()
            for bundle in BUNDLES:
                indices=[features("ABCD").index(n) for n in features(bundle)]
                assert np.allclose(features_all[:200,indices],compute(x[:200],r[:200],bundle),equal_nan=True)
            frame[features("ABCD")]=features_all
            if split=="development":
                for col in features("ABCD"):
                    missing.append(dict(window_s=w,feature=col,missing=frame[col].isna().sum(),n=len(frame),
                                     missing_fraction=frame[col].isna().mean(),unique=frame[col].nunique()))
            file=ROOT/"features"/f"{split}_{w:02d}s.parquet"
            assert not file.exists()
            frame.to_parquet(file,index=False,compression="zstd")
            timings.append(dict(split=split,window_s=w,n=len(frame),align_s=t1-t,features_s=dt,sha256=sha(file)))
            print(w,split,"kept",len(frame),"of",stats.candidates.sum(),"sessions",frame.session_id.nunique())
        dev=signals["development"]; test=signals["test"]
        # Use a tree only for restricted-radius integrity checks, no fitting of any transform.
        tree=cKDTree(dev)
        for tol in (0.,np.log(1.01)):
            count=tree.query_ball_point(test,tol,p=np.inf,return_length=True,workers=1)
            audit.append(dict(window_s=w,tolerance="exact" if tol==0 else "near_1pct_inclusive",
                pair_matches=count.sum(),test_windows_matched=(count>0).sum(),test_windows=len(test)))
            print("Overlap",w,tol,count.sum())
    sessions=pd.concat(meta,ignore_index=True)
    sessions["has_window"]=sessions.kept>0
    sessions["common_all_widths"]=sessions.groupby("session_id").has_window.transform("all")
    for keys,g in sessions.groupby(["split","window_s","application"]):
        base=dict(zip(["split","window_s","application"],keys))
        groups.append(dict(**base,min_observed=threshold(keys[1]),sessions=len(g),sessions_kept=g.has_window.sum(),
                  common_sessions=g.common_all_widths.sum(),candidates=g.candidates.sum(),kept=g.kept.sum(),dropped=g.dropped.sum(),
                  empty=g["empty"].sum(),window_coverage=g.kept.sum()/g.candidates.sum(),missing_slots=g.missing_slots.sum(),
                  edge_slots=g.edge_slots.sum(),recorded_seconds=g.observed_seconds.sum(),kept_seconds=g.retained_seconds.sum(),
                  signal_coverage=g.retained_seconds.sum()/g.observed_seconds.sum()))
    cov=pd.DataFrame(groups)
    assert (cov.candidates==cov.kept+cov.dropped).all()
    print(cov[cov.split=="development"].pivot(index="application",columns="window_s",values="window_coverage"))
    print(cov[cov.sessions_kept!=cov.sessions].to_string(index=False))
    csv("window_coverage.csv",cov)
    csv("window_session_coverage.csv",sessions)
    csv("all_width_overlap.csv",audit)
    csv("feature_build.csv",timings)
    csv("feature_missingness.csv",missing)
    save(CFG/"feature_sets.json",dict(groups=GROUPS,bundles=BUNDLES,
        widths=WIDTHS,minimums={str(w):threshold(w) for w in WIDTHS},split_lock=sha(CFG/"split_lock.json")))
    table_specs=[]
    for key,cols in GROUPS.items():
        for c in cols:
            unit="Mbps" if c.endswith("_mbps") and c!="cv_mbps" else "ms" if c.endswith("_ms") else "seconds" if c.endswith("seconds") else "ratio"
            table_specs.append(dict(group=key,name=c,unit=unit,source="latency_ms" if c.startswith("rtt_") else "traffic_bytes",
                 bundles="|".join(b for b,x in BUNDLES.items() if c in x),imputation="training-fold median (if missing)"))
    csv("feature_inventory.csv",table_specs)
if __name__=="__main__":
    make()
