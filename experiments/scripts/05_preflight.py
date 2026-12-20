"""Independent consistency checks before the model lock and test pass."""
from common import *
from ablate import *
import importlib
from records import checked_folds
from sklearn.metrics import confusion_matrix
from sklearn.metrics import f1_score,balanced_accuracy_score
from contrast import paired_effect

def main():
    guard(5);verify_plan()
    assert not (CFG/"model_lock.json").exists()
    assert not (ROOT/"evaluation"/"test").exists()
    blocked=False
    try:inputs(30,"test")
    except AssertionError as ex:
        blocked="sealed" in str(ex)
    assert blocked
    lock=importlib.import_module("05_lock")
    scoring=importlib.import_module("05_metrics")
    # The scoring functions require 26 sessions in 20 groups. Pick an equivalent shape from dev only.
    d=inputs(30)
    u=d[["session_id","group","application"]].drop_duplicates()
    lengths=u.groupby("group").size()
    multi=lengths[lengths>1].index.tolist()
    single=lengths[lengths==1].index.tolist()
    from itertools import combinations
    groups=next(list(g) for n in range(1,len(multi)+1) for g in combinations(multi,n)
                if sum(lengths[k]-1 for k in g)==6)
    for app in APPS:
        if app not in set(u[u.group.isin(groups)].application):
            groups.append(u[(u.application==app)&u.group.isin(single)].group.iloc[0])
    groups.extend(g for g in single if g not in groups and len(groups)<20)
    assert len(groups)==20 and u[u.group.isin(groups)].session_id.nunique()==26
    n=0
    for mid in pd.read_csv(RESULTS/"model_registry.csv").id:
        meta=lock.metadata_record(mid)
        m=joblib.load(ROOT/meta["artifact"])
        assert m.cfg==meta["config"] and sha(ROOT/meta["artifact"])==meta["sha256"]
        z=pd.read_parquet(ROOT/"evaluation"/"phase04"/(mid+".parquet"))
        z=z[z.group.isin(groups)].merge(d[["session_id","ts","application","category"]],on=["session_id","ts"],validate="1:1")
        if "routed" in z and "cluster_id" not in z:
            if "cluster" in z:z["cluster_id"]=z["cluster"]
            else:z["cluster_id"]=np.where(z.routed,0,-1)
        # Only metric function interfaces matter here. Do not report these dev-subset scores as test.
        cov=pd.Series(dict(kept=len(z),candidates=len(z),kept_seconds=len(z)*30,recorded_seconds=len(z)*30))
        row,per_class,cells,ss,h,route=scoring.summarize(z,meta,[],cov)
        assert np.isclose(row["accuracy"],(z.actual==z.prediction).mean())
        cm=np.array([a["count"] for a in cells]).reshape(len(per_class),-1)
        assert np.isclose(row["balanced_accuracy"],np.mean(np.diag(cm)/cm.sum(axis=1)))
        assert np.isclose(row["weighted_f1"],f1_score(z.actual,z.prediction,average="weighted",zero_division=0))
        zero=paired_effect(z,z.actual,z.prediction,z.prediction,labels(meta["task"]))
        assert zero["delta_accuracy"]==zero["delta_macro_f1"]==0 and not zero["changed"]
        n+=1
    weights,matched=importlib.import_module("05_collect").common_support()
    assert len({x.sum() for x in weights.values()})==1 and matched.common_seconds.min()>0
    for w in WIDTHS:
        frame=inputs(w)
        i,x,rt=lock.timed_inputs(w)[0]
        for b in PRIMARY:
            expected=frame[features(b)].to_numpy()[i]
            assert np.allclose(expected,lock.compute(x,rt,b),equal_nan=True)
    print("Preflight OK",n,"scorers, test loader blocked, five widths, common development seconds",int(weights[5].sum()))
if __name__=="__main__":
    with threadpool_limits(1):main()
