from study import *
from contrast import paired_effect
def main():
    tic=perf_counter();d=versions(frame(60),"V2").query("obs>0")
    rows=[]
    for key,value in dict(max_depth=8,min_samples_leaf=7,min_samples_split=20,max_features=.65,max_samples=.55,class_weight=None,n_estimators=72).items():
        cfg=dict(rf);cfg[key]=value;p,logs=cv(d,names,params=cfg)
        rows.extend(dict(parameter=key,value=str(value),**r) for r in logs)
    out("rf_one_parameter_sensitivity",rows)
    g=res=pd.read_csv(R/"adaptive_decisions.csv");ref=g[g.strategy=="adaptive"];gr=d.sort_values(["session_id","ts"]).reset_index(drop=True)
    # Decisions are stored fold by fold in the aligned session and time order.
    gr=gr.sort_values(["cv_fold","session_id","ts"]).reset_index(drop=True)
    assert np.array_equal(gr.cv_fold,ref.fold) and np.array_equal(gr.application,ref.application)
    eff=[]
    for strategy in ["fixed10","fixed30","fixed60"]:
        z=g[g.strategy==strategy];assert np.array_equal(z.application,ref.application)
        eff.append(dict(baseline=strategy,**paired_effect(gr,ref.application.to_numpy(),z.prediction.to_numpy(),ref.prediction.to_numpy(),APPS)))
    out("adaptive_paired_groups",eff)
    print("Sensitivity seconds",perf_counter()-tic)
if __name__=="__main__":main()
