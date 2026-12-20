"""Identify recording dependencies with Doris facts, then freeze one session manifest."""
from common import *
from itertools import combinations
import re
from sklearn.model_selection import StratifiedGroupKFold

def overlap_records(df,inv):
    keys=["event_time","traffic_bytes","protocol","org","country","region","city","connection"]
    # Exact multiset intersection. A repeated fact can match at most once.
    grouped={k:g for k,g in df.groupby("session_id",observed=True)}
    pairs=[]; edges=[]; exclude=set()
    for a,b in combinations(inv.itertuples(),2):
        if a.first_time>b.last_time or b.first_time>a.last_time:
            continue
        aa=grouped[a.session_id]; bb=grouped[b.session_id]
        def intersect(keys):
            l=aa[keys].copy(); r=bb[keys].copy()
            for side in [l,r]:
                side["multiplicity"]=side.groupby(keys,observed=True,dropna=False).cumcount()
            return len(l.merge(r,on=keys+["multiplicity"],how="inner",validate="1:1"))
        n=intersect(keys)
        full=intersect(keys+["latency_ms"]) if n else 0
        share=n/min(len(aa),len(bb))
        s=aa.groupby("event_time").traffic_bytes.sum()
        t=bb.groupby("event_time").traffic_bytes.sum()
        many=len(s.index.intersection(t.index))
        corr=s.corr(t) if many>10 else np.nan
        super_id=None
        if a.application!=b.application and share>=.95:
            assert share==1. and a.events!=b.events and corr>.99
            small,large=sorted([a,b],key=lambda x:x.events)
            # Do not change either source label. Keep the more specific capture.
            super_id=large.session_id
            exclude.add(super_id)
        edges.append((a.session_id,b.session_id,"overlapping_clock_intervals"))
        pairs.append(dict(session_a=a.session_id,session_b=b.session_id,application_a=a.application,
            application_b=b.application,matched_events_no_rtt=n,matched_events_including_rtt=full,
            smaller_events=min(a.events,b.events),fraction_smaller=share,matched_seconds=many,
            bytes_pearson=corr,exclude_superset=super_id))
    for a,b in combinations(inv.itertuples(),2):
        stem=lambda r:re.match(r"[A-Za-z]+[0-9]+",Path(r.session_id).stem)
        if a.scope==b.scope=="Global" and a.application==b.application and a.application in GAMES:
            if a.first_time.date()==b.first_time.date() and stem(a).group()==stem(b).group():
                edges.append((a.session_id,b.session_id,"global_same_game_index_and_calendar_day"))
        if a.file_sha256==b.file_sha256 or a.ordered_core_sha256==b.ordered_core_sha256:
            edges.append((a.session_id,b.session_id,"identical_source_or_trajectory"))
            exclude.add(b.session_id)
    return pd.DataFrame(pairs),edges,exclude

def components(ids,edges):
    parent={k:k for k in ids}
    def root(x):
        while parent[x]!=x:
            parent[x]=parent[parent[x]]
            x=parent[x]
        return x
    for a,b,_ in edges:
        owner,child=sorted([root(a),root(b)])
        parent[child]=owner
    names={k:f"G{i+1:03d}" for i,k in enumerate(sorted(set(map(root,ids))))}
    return {sid:names[root(sid)] for sid in ids}

def stratify(frame,n_folds,seed):
    """Choose the first minimum label-imbalance assignment. Never use features, coverage or model scores."""
    app=frame.application.to_numpy()
    group=frame.group.to_numpy()
    n=len(frame)
    counts=pd.crosstab(frame.application,frame.group).gt(0).sum(axis=1)
    assert counts.min()>=n_folds
    ideal=np.array([(app==k).sum() for k in APPS])/n_folds
    data=np.arange(n)
    best=None
    for trial in range(64):
        splitter=StratifiedGroupKFold(n_splits=n_folds,shuffle=True,random_state=seed+trial)
        folds=np.full(n,-1,dtype=int)
        for i,(_,v) in enumerate(splitter.split(data,app,group)):
            folds[v]=i
        alloc=np.array([[( (folds==j)&(app==k) ).sum() for k in APPS] for j in range(n_folds)])
        if alloc.min()==0: continue
        group_min=min(len(set(group[(folds==j)&(app==k)])) for k in APPS for j in range(n_folds))
        score=(max(0,2-group_min), np.square((alloc-ideal)/ideal).sum(),trial)
        if best is None or score<best[0]:
            best=(score,folds.copy(),seed+trial)
    assert best is not None
    return best[1],best[2]

def main():
    guard(2)
    inv=pd.read_csv(RESULTS/"dataset_inventory.csv",parse_dates=["first_time","last_time"])
    fact=facts()
    assert not fact.duplicated(["session_id","seq"]).any()
    assert not fact.duplicated(["kafka_partition","kafka_offset"]).any()
    assert set(inv.application)==set(APPS)
    pairs,edges,excluded=overlap_records(fact,inv)
    print(pairs.query("fraction_smaller > .95")[["matched_events_no_rtt","matched_events_including_rtt","fraction_smaller","bytes_pearson"]])
    legacy=set(read(CFG/"legacy_splits_and_rules.json")["benchmark"]["test_session_ids"])
    pairs["legacy_cross_split"]=pairs.session_a.isin(legacy)!=pairs.session_b.isin(legacy)
    inv["group"]=inv.session_id.map(components(inv.session_id.tolist(),edges))
    basecols=["session_id","application","category","group","scope","access_country","access_operator","connection","file_sha256"]
    manifest=inv[basecols].copy()
    manifest["split"]="excluded"
    manifest["reason"]=np.where(inv.session_id.isin(excluded),"cross_label_superset","")
    clean=manifest[~manifest.session_id.isin(excluded)].copy()
    assert len(clean)>0 and not clean.file_sha256.duplicated().any()
    holdout,outer_seed=stratify(clean,5,SEED)
    # Fold zero was specified before seeing any window-level feature or performance.
    manifest.loc[clean.index,"split"]=np.where(holdout==0,"test","development")
    dev=manifest[manifest.split=="development"]
    fold,cv_seed=stratify(dev,4,SEED+1000)
    manifest["cv_fold"]=-1
    manifest.loc[dev.index,"cv_fold"]=fold
    manifest["split_seed"]=outer_seed
    manifest["cv_seed"]=cv_seed
    dev=manifest[manifest.split=="development"]
    assert not set(dev.group)&set(manifest.query("split=='test'").group)
    assert dev.groupby("group").cv_fold.nunique().max()==1
    assert dev.groupby("cv_fold").application.nunique().min()==len(APPS)
    assert manifest.query("split=='test'").application.nunique()==len(APPS)
    inner=[]
    inner_seeds={}
    for outer in range(4):
        tr=dev[dev.cv_fold!=outer]
        fold_i,seed_i=stratify(tr,3,SEED+2000+100*outer)
        inner_seeds[str(outer)]=seed_i
        inner.append(tr[["session_id","group","application"]].assign(outer_fold=outer,inner_fold=fold_i,inner_seed=seed_i))
    inner=pd.concat(inner,ignore_index=True)
    cvg=[]
    for name,m in [("development",dev),("test",manifest[manifest.split=="test"]),("excluded",manifest[manifest.split=="excluded"])]+[
        (f"validation_{i}",dev[dev.cv_fold==i]) for i in range(4)]:
        for label,sub in [("ALL",m)]+[(label,m[m.application==label]) for label in APPS]:
            cvg.append(dict(split=name,application=label,sessions=len(sub),groups=sub.group.nunique(),
                 global_sessions=(sub.scope=="Global").sum(),local_sessions=(sub.scope=="Local").sum()))
    print(pd.crosstab(manifest.application,manifest.split))
    print(pd.crosstab(dev.application,dev.cv_fold))
    print(pd.DataFrame(cvg).query("application=='ALL'"))
    print("Seed",outer_seed,cv_seed,inner_seeds)
    print("Legacy mixed groups",inv.assign(hold=inv.session_id.isin(legacy)).groupby("group").hold.nunique().gt(1).sum())
    assert len(inner)==3*len(dev)
    csv("capture_overlap.csv",pairs)
    csv("group_edges.csv",pd.DataFrame(edges,columns=["session_a","session_b","reason"]))
    csv("split_manifest.csv",manifest)
    csv("inner_folds.csv",inner)
    csv("split_class_coverage.csv",cvg)
    save(CFG/"split_lock.json",dict(frozen_utc=now(),seed=SEED,holdout_fold=0,outer_seed=outer_seed,
        cv_seed=cv_seed,inner_seeds=inner_seeds,n_folds=4,inner_folds=3,
        manifest_sha256=sha(RESULTS/"split_manifest.csv"),nested_sha256=sha(RESULTS/"inner_folds.csv"),
        data_sha256=sha(SNAP),test_rule="20% SGKF split fold 0 before windowing; development-only 4x3 grouped CV",
        selection="64 seeds using file-class counts and group support only, no model or features",
        no_predictors=["session_id","group","file","protocol","geography","operator","connection","scope","ids","application","category","absolute_time","kafka"],
        windows=[5,10,15,30,60],threshold="max(2,ceil(window_seconds/3))",bootstrap_draws=2000))
if __name__=="__main__":
    main()
