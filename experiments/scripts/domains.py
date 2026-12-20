"""Development-only domain diagnostics. Drop every sibling group on the training side."""
from common import *
from sklearn.metrics import accuracy_score, f1_score, balanced_accuracy_score
def partitions(dev):
    assert set(dev.split)=={"development"}
    for field in ["scope","access_country","access_operator","connection"]:
        for target in sorted(dev[field].unique()):
            va=dev[dev[field]==target]
            tr=dev[~dev.group.isin(va.group)]
            shared=sorted(set(va.application)&set(tr.application))
            tx=tr[tr.application.isin(shared)]; vx=va[va.application.isin(shared)]
            info=dict(domain=field,unseen_value=target,train_sessions=tx.session_id.nunique(),
               heldout_sessions=va.session_id.nunique(),evaluated_sessions=vx.session_id.nunique(),
               heldout_groups=va.group.nunique(),train_groups=tx.group.nunique(),
               classes="|".join(shared),n_classes=len(shared),excluded_classes="|".join(sorted(set(va.application)-set(shared))),
               test_windows=len(vx),heldout_windows=len(va),removed_sibling_sessions=dev.session_id.nunique()-va.session_id.nunique()-tr.session_id.nunique())
            assert not set(tx.group)&set(vx.group)
            yield info,tx,vx
def evaluate_domains(dev,features,factory,model_name):
    rows=[]
    for info,t,v in partitions(dev):
        for task,ycol in [("binary","category"),("multiclass","application")]:
            rec=dict(**info,task=task,model=model_name)
            labels=sorted(set(v[ycol]))
            if len(labels)<2 or set(t[ycol])!=set(labels):
                rows.append(dict(**rec,status="infeasible_fewer_than_two_shared_classes"))
                continue
            model=factory()
            p=model.fit(t[features].to_numpy(),t[ycol].to_numpy()).predict(v[features].to_numpy())
            rows.append(dict(**rec,status="evaluated",accuracy=accuracy_score(v[ycol],p),
                        macro_f1=f1_score(v[ycol],p,labels=labels,average="macro",zero_division=0),
                        balanced_accuracy=balanced_accuracy_score(v[ycol],p)))
    return pd.DataFrame(rows)
