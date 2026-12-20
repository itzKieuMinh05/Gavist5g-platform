"""Blind consistency checks, development-only proxy probes and permutation negatives."""
from common import *
from records import *
from uncertainty import intervals
from scipy.spatial import cKDTree
from sklearn.feature_extraction import DictVectorizer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.tree import DecisionTreeClassifier
from sklearn.dummy import DummyClassifier
def audit_windows(sec,m,w=30):
    series=[]; meta=[]
    for sid,g in sec.groupby("session_id",sort=True):
        bins,x,_,_=align(g,w)
        valid=np.isfinite(x).sum(axis=1)>=threshold(w)
        series.append(x[valid])
        meta.extend((sid,b) for b in bins[valid])
    z=np.vstack(series)
    wf=pd.DataFrame(meta,columns=["session_id","ts"]).merge(m,on="session_id",how="left",validate="m:1")
    x=old_features(z)
    wf[list(OLD)]=x
    return wf,z

def check_pairs(wf,z):
    # A near match requires the same missing mask and <=1% distance in (bytes+1)
    # in every second. A close feature vector alone does not establish duplication.
    raw=np.where(np.isnan(z),-5,np.log1p(z*125000))
    legacy=wf.session_id.isin(read(CFG/"legacy_splits_and_rules.json")["benchmark"]["test_session_ids"]).to_numpy()
    rows=[]
    def crossing(key,left,right):
        for kind,values,tol in [("trajectory_exact",raw,0.),("trajectory_near_inclusive",raw,np.log(1.01)),
                ("5_stats_exact",wf[list(OLD)].to_numpy(),0.),
                ("5_stats_near_inclusive",np.log(wf[list(OLD)].to_numpy()+1e-10),np.log(1.01))]:
            a,b=values[left],values[right]
            found=cKDTree(a).query_ball_tree(cKDTree(b),tol,p=np.inf)
            rows.append(dict(comparison=key,check=kind,train_windows=len(a),evaluation_windows=len(b),
                             matched_pairs=sum(map(len,found)),matched_train_windows=sum(map(bool,found))))
    crossing("legacy_full",~legacy,legacy)
    dev=wf.split.eq("development").to_numpy()
    crossing("new_locked_blind",dev,wf.split.eq("test").to_numpy())
    for i in range(4):
        v=wf.cv_fold.eq(i).to_numpy()
        crossing(f"new_validation_{i}",dev&~v,v)
    return pd.DataFrame(rows)

def evaluate(yn,p,labels):
    return dict(accuracy=accuracy_score(yn,p),macro_f1=f1_score(yn,p,labels=labels,average="macro",zero_division=0))
def controls(dev):
    x=dev[list(OLD)].to_numpy()
    out=[]; fold_rows=[]; neg=[]
    rng=np.random.default_rng(SEED)
    perm=[shuffled_labels(dev,rng) for _ in range(50)]
    folds=list(checked_folds(dev))
    for task,labels in [("binary",BINARY),("multiclass",APPS)]:
        y=dev.category.to_numpy() if task=="binary" else dev.application.to_numpy()
        for name,model,xx in [
             ("prior",DummyClassifier(strategy="prior"),x),
             ("mean_stump",DecisionTreeClassifier(max_depth=1,min_samples_leaf=15,random_state=SEED),x[:,:1]),
             ("limited_tree",DecisionTreeClassifier(max_depth=5,min_samples_leaf=15,random_state=SEED),x),
             ("legacy_RF",RandomForestClassifier(n_estimators=30,max_depth=5,random_state=SEED,n_jobs=1),x)]:
            p=np.empty(len(y),object)
            for k,tr,va in folds:
                model.fit(xx[tr],y[tr]); p[va]=model.predict(xx[va])
                fold_rows.append(dict(task=task,control=name,fold=k,train_n=len(tr),valid_n=len(va),
                        **evaluate(y[va],p[va],labels)))
            out.append(dict(task=task,control=name,windows=len(y),**evaluate(y,p,labels),**intervals(dev,y,p,labels)))
        for draw,yp in enumerate(perm):
            shuffled=category(yp) if task=="binary" else yp
            pred=np.empty(len(y),object)
            for k,tr,va in folds:
                tree=DecisionTreeClassifier(max_depth=5,min_samples_leaf=15,random_state=SEED)
                tree.fit(x[tr],shuffled[tr]); pred[va]=tree.predict(x[va])
            neg.append(dict(task=task,draw=draw,**evaluate(shuffled,pred,labels)))
    return pd.DataFrame(out),fold_rows,pd.DataFrame(neg)

def shortcut_probes(sec_dev,md):
    # Use held-out development sessions as the unit, not repeated windows.
    x=[]
    for sid,d in sec_dev.groupby("session_id",observed=True):
        x.append({"session_id":sid,"protocol":{str(k):float(v) for k,v in d.protocol.value_counts(normalize=True).items() if v>0},
            "org_all":{str(k):float(v) for k,v in d.org.value_counts(normalize=True).items() if v>0}})
    m=md.merge(pd.DataFrame(x),on="session_id",validate="1:1")
    vals={"geography":[{"country":r.access_country} for r in m.itertuples()],
          "access_operator":[{"operator":r.access_operator} for r in m.itertuples()],
          "scope_connection":[{"scope":r.scope,"connection":r.connection} for r in m.itertuples()],
          "protocol":m.protocol.tolist(),"org_all":m.org_all.tolist()}
    out=[]
    for task,y,labels in [("binary",m.category.to_numpy(),BINARY),("multiclass",m.application.to_numpy(),APPS)]:
        for desc,xx in vals.items():
            p=np.empty(len(m),object)
            for k,tr,va in checked_folds(m):
                v=DictVectorizer(sparse=False)
                train=v.fit_transform([xx[j] for j in tr])
                test=v.transform([xx[j] for j in va])
                rf=RandomForestClassifier(n_estimators=60,max_depth=5,n_jobs=1,random_state=SEED)
                p[va]=rf.fit(train,y[tr]).predict(test)
            out.append(dict(task=task,proxy=desc,sessions=len(m),**evaluate(y,p,labels)))
    return pd.DataFrame(out)
def main():
    guard(2)
    f=facts()
    m=manifest()
    sec=seconds(f)
    wf,z=audit_windows(sec,m)
    w=pd.read_parquet(DATA/"legacy_doris_30s.parquet")
    w["ts"]=w.window_start.to_numpy(dtype="datetime64[s]").astype("int64")
    ordered=w.set_index(["session_id","ts"]).loc[pd.MultiIndex.from_frame(wf[["session_id","ts"]])]
    assert len(w)==len(wf) and np.allclose(ordered[list(OLD)],wf[list(OLD)],atol=1e-11,rtol=1e-11)
    assert (ordered.label_name.to_numpy()==wf.category.to_numpy()).all()
    overlaps=check_pairs(wf,z)
    print(overlaps.to_string(index=False))
    # Refuse to train if even one unaccounted exact held-out time series remains.
    assert overlaps[overlaps.comparison.str.startswith("new_") & overlaps.check.eq("trajectory_exact")].matched_pairs.sum()==0
    dev=wf[wf.split=="development"].reset_index(drop=True)
    require_clean(dev,wf[wf.split=="test"])
    controls_out,folds,neg=controls(dev)
    md=m[m.split=="development"]
    probes=shortcut_probes(f[f.session_id.isin(md.session_id)],md)
    print(probes.to_string(index=False))
    print(controls_out.to_string(index=False))
    print(neg.groupby("task").macro_f1.agg(["mean","std","max"]))
    inv=pd.read_csv(RESULTS/"dataset_inventory.csv")
    legacy=set(read(CFG/"legacy_splits_and_rules.json")["benchmark"]["test_session_ids"])
    old=m.assign(old_test=m.session_id.isin(legacy))
    pairs=pd.read_csv(RESULTS/"capture_overlap.csv")
    dup=pairs[pairs.fraction_smaller>=.95]
    checks=[
      ("duplicate_event_ids",int(f.duplicated(["session_id","seq"]).sum()),"PASS"),
      ("duplicate_kafka_positions",int(f.duplicated(["kafka_partition","kafka_offset"]).sum()),"PASS"),
      ("same_file_sha256",int(inv.file_sha256.duplicated().sum()),"PASS"),
      ("same_ordered_time_length_artt",int(inv.ordered_core_sha256.duplicated().sum()),"PASS"),
      ("legacy_file_overlap",int(old.groupby("session_id").old_test.nunique().gt(1).sum()),"PASS"),
      ("legacy_dependent_groups_across_split",int(old.groupby("group").old_test.nunique().gt(1).sum()),"RISK"),
      ("cross_label_session_containments",len(dup),"EXCLUDED_SUPERSETS"),
      ("contained_events_excluding_RTT",int(dup.matched_events_no_rtt.sum()),"EXCLUDED_SUPERSETS"),
      ("legacy_cross_label_pairs_across_split",int(dup.legacy_cross_split.sum()),"RISK"),
      ("active_group_overlap",int(m[m.split!="excluded"].groupby("group").split.nunique().gt(1).sum()),"PASS"),
      ("active_content_conflicts",int((~dup.exclude_superset.isin(m[m.split=="excluded"].session_id)).sum()),"PASS"),
      ("outer_cv_group_overlap",int(md.groupby("group").cv_fold.nunique().gt(1).sum()),"PASS"),
      ("legacy_recomputed_5_feature_windows",len(w),"PASS")]
    inner=pd.read_csv(RESULTS/"inner_folds.csv")
    for fold,g in inner.groupby("outer_fold"):
        tr=md[md.cv_fold!=fold]
        assert set(tr.session_id)==set(g.session_id) and g.groupby("group").inner_fold.nunique().max()==1
        assert g.groupby("inner_fold").application.nunique().min()==7
    checks.append(("inner_cv_group_overlap",0,"PASS"))
    assert all(v==0 for k,v,s in checks if s=="PASS" and not k.startswith("legacy_recomputed"))
    csv("leakage_checks.csv",pd.DataFrame(checks,columns=["check","count","status"]))
    csv("window_duplicate_checks.csv",overlaps)
    csv("shortcut_probes.csv",probes)
    csv("session_shuffle.csv",neg)
    csv("leakage_controls.csv",controls_out)
    csv("leakage_control_folds.csv",folds)
    # Persist data partitions separately after split lock. No application/region/ID fields in signal columns.
    for split in ("development","test"):
        cut=sec[sec.session_id.isin(m[m.split==split].session_id)]
        dest=DATA/f"seconds_{split}.parquet"
        assert not dest.exists()
        cut.to_parquet(dest,index=False,compression="zstd")
if __name__=="__main__":
    main()
