"""Offline assertions for counts, fold independence, missing data, causal prefixes and hashes."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from study import *
from PIL import Image
def run():
    read_csv=lambda name:pd.read_csv(R/(name+".csv"))
    grid=read_csv("observation_policy_comparison")
    assert len(grid)==35 and grid.groupby("w").policy.nunique().eq(7).all()
    held=manifest().query("split=='test'")
    for w,z in grid.groupby("w"):
        a=frame(w);d=versions(a,"V2")
        assert not set(a.group)&set(held.group) and not set(a.session_id)&set(held.session_id)
        assert d.groupby("group").cv_fold.nunique().max()==1 and set(d.application)==set(APPS)
        assert not set(names)&{"group","application","session_id","access_operator","first_time","cv_fold"}
        assert d.loc[d.obs==0,names[:-1]].isna().all().all() and not np.isinf(d[names]).any().any()
        for r in z.itertuples():
            assert len(d)==r.candidates==r.empty+r.nonempty==r.correct+r.incorrect+r.abstain
            assert (d.obs>=r.min_obs).sum()==r.eligible==r.predicted
        assert z[z.policy=="one"].iloc[0].nonempty_coverage==1
        o=pd.read_parquet(P/"data"/f"policy_oof_{w}.parquet")
        for n,g in z.groupby("min_obs"):
            pred=o["min_"+str(n)]
            assert (pred==o.application).sum()==g.correct.iloc[0] and (pred=="Unknown").sum()==g.abstain.iloc[0]
    s=np.array([[np.nan,2,np.nan,np.nan,np.nan],[np.nan]*5]);r=np.full_like(s,np.nan);z=compute(s[:1],r[:1])
    assert z[0,names.index("std_mbps")]==0 and np.isnan(z[0,names.index("rtt_mean_ms")]) and np.isnan(z[0,names.index("mean_abs_delta_mbps")])
    lock=read(P/"configs"/"candidate_lock.json")
    for k,rec in lock["candidates"].items():assert sha(P/"models"/(k+".joblib"))==rec["artifact_sha256"]
    assert set(read_csv("open_set_evaluation").unknown)==set(APPS) and len(read_csv("open_set_evaluation"))==28
    assert len(read_csv("sota_reproduction_results"))==8 and len(read_csv("verified_papers"))==2
    for f in (P/"figures").glob("*.png"):
        with Image.open(f) as im:im.verify()
    assert len(list((P/"figures").glob("*.png")))==5
    p=read_csv("performance_benchmark")
    assert len(p)==36 and p.windows.nunique()==1 and p.logical_cpu.nunique()==1
    assert sha(SNAP)==lock["snapshot_sha256"] and read(P/"logs"/"prior_integrity.json")["protected_files"]==88
    assert read_csv("hybrid_routing_analysis").changed.sum()==0
    print("PASS: 35 policies, missing-value contracts, 4 grouped folds, sealed test isolation, OOF counts, 4 model hashes, 28 open-set cells, 8 literature runs, 36 timing cells, 5 figures.")
if __name__=="__main__":run()
