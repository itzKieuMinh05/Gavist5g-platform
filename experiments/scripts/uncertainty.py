"""Resample whole capture groups. Never resample individual windows."""
from common import *
def intervals(frame,y,pred,labels,draws=2000,seed=SEED):
    # Matrix columns include a single catch-all for rejections.
    names={x:i for i,x in enumerate(labels)}
    n=len(labels)
    idx,groups=pd.factorize(frame.group,sort=True)
    cm=np.zeros((len(groups),n,n+1),dtype=np.int64)
    np.add.at(cm,(idx,[names[i] for i in y],[names.get(j,n) for j in pred]),1)
    rng=np.random.default_rng(seed)
    weights=rng.multinomial(len(groups),np.full(len(groups),1/len(groups)),size=draws)
    sims=(weights@cm.reshape(len(groups),-1)).reshape(draws,n,n+1)
    diag=np.diagonal(sims,axis1=1,axis2=2)
    support=sims.sum(axis=2)
    valid=(support>0).all(axis=1)
    acc=diag.sum(axis=1)/support.sum(axis=1)
    f1=(2*diag[valid]/(support[valid]+sims[valid,:,:n].sum(axis=1))).mean(axis=1)
    a,b=np.percentile(acc,[2.5,97.5])
    c,d=np.percentile(f1,[2.5,97.5]) if valid.sum()>=200 else (np.nan,np.nan)
    return dict(groups=len(groups),bootstrap_draws=draws,complete_draws=valid.sum(),
        min_groups_per_class=int((cm.sum(axis=2)>0).sum(axis=0).min()),
        accuracy_low=a,accuracy_high=b,macro_f1_low=c,macro_f1_high=d)
