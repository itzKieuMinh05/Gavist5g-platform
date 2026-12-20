"""Descriptive paired cluster bootstrap. Rejections count as errors."""
from common import *
def paired_effect(frame,y,left,right,labels,draws=2000):
    y=np.asarray(y);left=np.asarray(left);right=np.asarray(right)
    assert len(frame)==len(y)==len(left)==len(right)
    k=len(labels); code={s:i for i,s in enumerate(labels)}
    index,groups=pd.factorize(frame.group,sort=True)
    weights=np.random.default_rng(SEED).multinomial(len(groups),np.full(len(groups),1/len(groups)),size=draws)
    def sample(pred):
        cells=np.zeros((len(groups),k,k+1),dtype=np.int64)
        np.add.at(cells,(index,[code[s] for s in y],[code.get(s,k) for s in pred]),1)
        cm=np.concatenate([cells.sum(axis=0,keepdims=True),(weights@cells.reshape(len(groups),-1)).reshape(-1,k,k+1)])
        tp=np.diagonal(cm,axis1=1,axis2=2)
        support=cm.sum(axis=2)
        present=(support>0).all(axis=1)
        acc=tp.sum(axis=1)/support.sum(axis=1)
        f1=(2*tp[present]/(support[present]+cm[present,:,:k].sum(axis=1))).mean(axis=1)
        return acc,f1
    a,f=sample(left);b,g=sample(right)
    assert len(f)==len(g) and len(f)>=1
    diff=b-a;delta=g-f
    aa=np.percentile(diff[1:],[2.5,97.5])
    ff=np.percentile(delta[1:],[2.5,97.5]) if len(delta)>200 else [np.nan]*2
    changed=left!=right
    return dict(windows=len(y),groups=len(groups),draws=draws,complete_draws=len(delta)-1,changed=int(changed.sum()),
        improved=int(((right==y)&changed).sum()),lost=int(((left==y)&changed).sum()),groups_changed=len(set(index[changed])),
        delta_accuracy=diff[0],acc_delta_low=aa[0],acc_delta_high=aa[1],
        delta_macro_f1=delta[0],macro_delta_low=ff[0],macro_delta_high=ff[1])
