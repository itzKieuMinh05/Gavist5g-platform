"""Evaluate the observation filter on development only. Never assign zero traffic to a gap."""
from common import *
from ablate import *
from records import align,threshold
from signals import compute
from sklearn.metrics import recall_score
def extended(sec,w):
    meta=[];xs=[];rs=[];empty=0
    for sid,g in sec.groupby("session_id",sort=True):
        times,x,r,_=align(g,w)
        obs=np.isfinite(x).sum(axis=1)
        use=obs>0
        meta.extend(zip([sid]*use.sum(),times[use],obs[use]))
        xs.append(x[use]);rs.append(r[use]);empty+=int((~use).sum())
    m=pd.DataFrame(meta,columns=["session_id","ts","observed_seconds"]).merge(manifest(),on="session_id",validate="m:1")
    a=compute(np.vstack(xs),np.vstack(rs))
    d=inputs(w);k=m.observed_seconds>=threshold(w)
    assert np.array_equal(m.session_id[k],d.session_id) and np.array_equal(m.ts[k],d.ts)
    assert np.allclose(a[k],d[features("ABCD")],equal_nan=True)
    return m,a,empty
def main():
    guard(5);verify_plan()
    assert not (CFG/"model_lock.json").exists()
    sec=pd.read_parquet(DATA/"seconds_development.parquet")
    result=[];app=[]
    for w in [5,30,60]:
        d,x,empty=extended(sec,w)
        primary=d.observed_seconds.to_numpy()>=threshold(w)
        strict=d.observed_seconds.to_numpy()>=np.ceil(w*2/3)
        windows=pd.read_csv(RESULTS/"development_coverage.csv").set_index("window_s").loc[w]
        assert len(d)+empty==windows.candidates
        for t in ["binary","multiclass"]:
            y=y_of(d,t)
            for fit_rule in ["primary","any_observed"]:
                p=np.empty(len(d),dtype=object)
                for k,tr,va in checked_folds(d):
                    if fit_rule=="primary":tr=tr[primary[tr]]
                    model=estimator(conf(t,"RF")).fit(x[tr],y[tr])
                    p[va]=model.predict(x[va])
                if fit_rule=="primary":
                    chk=pd.read_parquet(OOF5/f"ABCD{w}.parquet")
                    assert np.array_equal(chk[t+"_RF"],p[primary])
                for title,mask in [("primary",primary),("below_cutoff",~primary),("any_observed",np.ones(len(d),bool)),
                                   ("at_least_two_thirds",strict)]:
                    matches=y[mask]==p[mask]
                    result.append(dict(task=t,bundle="ABCD",model="RF",width_s=w,fit_rule=fit_rule,score_rule=title,
                      classes_present=len(set(y[mask])),windows=mask.sum(),sessions=d[mask].session_id.nunique(),
                      candidates=int(windows.candidates),empty=empty,coverage=mask.sum()/windows.candidates,
                      fraction_candidates_correct=matches.sum()/windows.candidates,
                      fraction_seconds_scored=d.observed_seconds[mask].sum()/windows.seconds,
                      accuracy=matches.mean(),macro_f1_all=macro(y[mask],p[mask],t),
                      macro_f1_present=f1_score(y[mask],p[mask],labels=sorted(set(y[mask])),average="macro",zero_division=0)))
                    for label in APPS:
                        sel=mask & (d.application.to_numpy()==label)
                        app.append(dict(task=t,width_s=w,fit_rule=fit_rule,score_rule=title,application=label,
                                windows=sel.sum(),sessions=d.session_id[sel].nunique(),
                                recall=(p[sel]==y[sel]).mean() if sel.any() else None))
        print(w,int(windows.candidates),len(d),primary.sum(),strict.sum(),flush=True)
    assert len(result)==48 and len(app)==336
    csv("coverage_sensitivity.csv",result);csv("coverage_sensitivity_by_app.csv",app)
    print(pd.DataFrame(result).query("fit_rule=='primary' and width_s==30")[["task","score_rule","coverage","accuracy","macro_f1_present"]])
if __name__=="__main__":
    with threadpool_limits(1):main()
