from study import *
from sklearn.metrics import precision_recall_fscore_support
def main():
    import time
    full=[];cls=[];tic=time.monotonic()
    policies=pd.read_csv(R/"observation_policy_comparison.csv")
    for w in [30,60,5,10,15]:
        d=versions(frame(w),"V2").reset_index(drop=True);subset=policies[policies.w==w];oof={}
        for n,g in subset.groupby("min_obs"):
            keep=d.obs>=n;s=d[keep];p=cv(s,names)[0];pred=np.full(len(d),"Unknown",object);pred[keep]=p
            assert (d.application==pred).sum()==g.correct.iloc[0]
            oof["min_"+str(n)]=pred
            for policy in g.policy:
                for pop,mask in [("all_candidates",np.ones(len(d),bool)),("nonempty",d.obs>0),("eligible",keep),("common",d.obs>=subset.min_obs.max())]:
                    y=d.application[mask];pp=pred[mask];pr,re,f,sup=precision_recall_fscore_support(y,pp,labels=APPS,zero_division=0)
                    full.append(dict(width_s=w,policy=policy,population=pop,windows=len(y),abstentions=(pp=="Unknown").sum(),macro_f1=f.mean(),correct_yield=(y==pp).mean()))
                    cls.extend(dict(width_s=w,policy=policy,population=pop,label=a,precision=i,recall=j,f1=k,support=t) for a,i,j,k,t in zip(APPS,pr,re,f,sup))
        z=d[["session_id","ts","obs","application","group","cv_fold"]].assign(**oof);z.to_parquet(P/"data"/f"policy_oof_{w}.parquet",index=False)
    out("full_candidate_metrics",full);out("policy_class_metrics",cls);print("B accounting",time.monotonic()-tic)
if __name__=="__main__":main()
