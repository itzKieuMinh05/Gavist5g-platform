from study import *
from sklearn.metrics import f1_score
def main():
    start=perf_counter()
    # Check all features for forbidden metadata and measure development-fold collisions under relaxed thresholds.
    sec=pd.read_parquet(DATA/"seconds_development.parquet");m=manifest().set_index("session_id");rows=[]
    for w in [5,10,15,30,60]:
        chunks=[]
        for sid,g in sec.groupby("session_id",sort=True):
            ts,x,r,_=align(g,w);obs=np.isfinite(x).sum(1);x=x[obs>0];obs=obs[obs>0]
            # Missing slots have their own code. Approximate hash rounds observed log-byte sizes to 1% bins.
            vals=np.where(np.isfinite(x),np.rint(np.nan_to_num(x)*125000),-1).astype("<i8")
            approx=np.where(vals>=0,np.rint(np.log1p(np.maximum(vals,0))/np.log(1.01)),-1).astype("<i8")
            z=pd.DataFrame(dict(exact=[v.tobytes() for v in vals],rounded=[v.tobytes() for v in approx],obs=obs,fold=int(m.loc[sid,"cv_fold"]),group=m.loc[sid,"group"],application=m.loc[sid,"application"]));chunks.append(z)
        z=pd.concat(chunks,ignore_index=True)
        for n in [1,threshold(w)]:
            sub=z[z.obs>=n]
            for key in ["exact","rounded"]:
                groups=sub.groupby(key)
                match=groups.fold.transform("nunique")>1
                rows.append(dict(w=w,min_obs=n,key=key,windows=len(sub),matched_across_outer_folds=match.sum(),different_labels=(match&(groups.application.transform("nunique")>1)).sum(),matching_fraction=match.mean()))
    out("development_trajectory_collisions",rows)
    hist=old("dataset_inventory")
    for r in hist.itertuples():assert sha(REPO/r.source_file)==r.file_sha256
    protected=read(CFG/"protected_files.json")
    assert all(sha(REPO/p)==h for p,h in protected.items())
    for phase in range(1,9):
        rec=read(REPORT/f"phase_{phase:02d}_check.json");assert all(sha(ROOT/p)==h for p,h in rec["outputs"].items())
    facts09=read(REPORT/"run_manifest.json")
    assert all(sha(ROOT/p)==meta["sha256"] for p,meta in facts09["artifacts"].items())
    prior={}
    for p in [*[REPORT/n for n in ["FINAL_ML_EVALUATION.md","leakage_audit.md","development_diagnostics.md","model_selection.md","benchmark_methodology.md","integration_plan.md"]],ROOT/"scripts"/"records.py",ROOT/"scripts"/"signals.py",*[RESULTS/(n+".csv") for n in ["application_test_coverage","coverage_sensitivity","context_time_challenges"]]]:
        prior[str(p.relative_to(ROOT))]=sha(p)
    save(P/"logs"/"prior_integrity.json",dict(prior_artifacts=len(facts09["artifacts"]),source_csv=len(hist),protected_files=len(protected),priority_files=prior,elapsed_s=perf_counter()-start))
if __name__=="__main__":main()
