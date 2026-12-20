"""Summarize only the sealed prediction files. No training, model selection or inference."""
from common import *
from heldout import *
from learners import labels,measure,macro,route_metrics
from records import category
from uncertainty import intervals
from contrast import paired_effect
from sklearn.metrics import precision_recall_fscore_support,confusion_matrix,f1_score
from signals import matrix
from scipy.spatial import cKDTree

def robustness(frames,models):
    """Predictions stay fixed. Remove possible short-window collisions or one capture group."""
    overlap=pd.read_csv(RESULTS/"all_width_overlap.csv")
    diagnostics=[];influence=[]
    for w in sorted({m["width_s"] for m in models.values()}):
        def trajectory(split):
            ix,x,_,_=matrix(pd.read_parquet(DATA/f"seconds_{split}.parquet"),w)
            return ix,np.where(np.isnan(x),-5,np.log1p(x*125000))
        _,train=trajectory("development")
        ix,test=trajectory("test")
        tree=cKDTree(train)
        masks={}
        for kind,tol in [("exact",0.),("near_1pct_inclusive",np.log(1.01))]:
            cnt=tree.query_ball_point(test,tol,p=np.inf,return_length=True,workers=1)
            check=overlap[(overlap.window_s==w)&(overlap.tolerance==kind)].iloc[0]
            assert (cnt>0).sum()==check.test_windows_matched and cnt.sum()==check.pair_matches
            masks[kind]=cnt==0
        for mid,r in models.items():
            if r["width_s"]!=w:continue
            z=frames[mid];t=r["task"]
            assert np.array_equal(ix.ts,z.ts) and np.array_equal(ix.session_id,z.session_id)
            y=z.actual.to_numpy();p=z.prediction.to_numpy()
            for kind,mask in masks.items():
                assert set(y[mask])==set(labels(t))
                diagnostics.append(dict(id=mid,width_s=w,removed_rule=kind,removed=(~mask).sum(),
                    retained=mask.sum(),removed_correct=(p[~mask]==y[~mask]).sum(),**measure(y[mask],p[mask],t)))
            for key in sorted(z.group.unique()):
                use=z.group.to_numpy()!=key
                full=set(y[use])==set(labels(t))
                influence.append(dict(id=mid,group_removed=key,removed_windows=(~use).sum(),all_labels=full,
                    accuracy=(y[use]==p[use]).mean(),macro_f1=macro(y[use],p[use],t) if full else None))
    return diagnostics,influence

def session_rows(z,mid):
    rows=[]
    for sid,g in z.groupby("session_id",sort=True):
        freq=g.prediction.value_counts()
        tops=sorted(freq.index[freq==freq.max()])
        y=g.actual.iloc[0]
        assert g.actual.nunique()==g.group.nunique()==1
        rows.append(dict(id=mid,session_id=sid,group=g.group.iloc[0],application=g.application.iloc[0],
             actual=y,windows=len(g),correct=int((g.prediction==y).sum()),accuracy=(g.prediction==y).mean(),
             unknown=int((g.prediction=="Unknown").sum()),vote=tops[0],tie=len(tops)>1,vote_correct=tops[0]==y))
    return pd.DataFrame(rows)
def summarize(z,r,roles,coverage):
    mid=r["id"];task=r["task"];labs=labels(task)
    y=z.actual.to_numpy();p=z.prediction.to_numpy()
    assert set(y)==set(labs) and set(p)<=set(labs)|{"Unknown"}
    assert len(z)==coverage.kept and z.group.nunique()==20 and z.session_id.nunique()==26
    ss=session_rows(z,mid)
    classes=[]
    pr,rec,f1,support=precision_recall_fscore_support(y,p,labels=labs,zero_division=0)
    for label,prec,rr,f,n in zip(labs,pr,rec,f1,support):
        sub=z[z.actual==label]
        classes.append(dict(id=mid,task=task,model=r["name"],label=label,precision=prec,recall=rr,f1=f,support=n,
            sessions=sub.session_id.nunique(),groups=sub.group.nunique(),correct=int((sub.prediction==label).sum()),
            unknown=int((sub.prediction=="Unknown").sum()),mean_session_recall=ss.loc[ss.actual==label,"accuracy"].mean()))
    order=list(labs)+["Unknown"]
    cm=confusion_matrix(y,p,labels=order)[:-1]
    assert cm.sum()==len(z) and cm[:,-1].sum()==int((p=="Unknown").sum())
    cells=[dict(id=mid,actual=a,prediction=b,count=cm[i,j],row_fraction=cm[i,j]/cm[i].sum())
           for i,a in enumerate(labs) for j,b in enumerate(order)]
    keep=p!="Unknown";hits=y==p
    weights=1/z.groupby("session_id").ts.transform("size").to_numpy()
    row=dict(id=mid,task=task,model=r["name"],bundle=r["bundle"],width_s=r["width_s"],
        source=r["source"],selected_for="|".join(roles),n_features=len(r["features"]),sessions=len(ss),
        windows=len(z),correct=hits.sum(),errors=(~hits).sum(),**measure(y,p,task),
        balanced_accuracy=rec.mean(),weighted_f1=np.average(f1,weights=support),
        **intervals(z,y,p,labs),coverage=keep.mean(),unknown=int((~keep).sum()),
        accepted_macro_f1=macro(y[keep],p[keep],task) if keep.any() else None,
        accepted_accuracy=hits[keep].mean() if keep.any() else None,
        mean_session_accuracy=ss.accuracy.mean(),median_session_accuracy=ss.accuracy.median(),
        worst_session_accuracy=ss.accuracy.min(),groups_with_errors=ss.loc[ss.accuracy<1,"group"].nunique(),
        session_weighted_macro_f1=f1_score(y,p,labels=labs,sample_weight=weights,zero_division=0,average="macro"),
        session_vote_accuracy=ss.vote_correct.mean(),session_vote_macro_f1=macro(ss.actual,ss.vote,task),
        session_vote_ties=int(ss.tie.sum()),candidate_windows=int(coverage.candidates),
        window_coverage=len(z)/coverage.candidates,signal_coverage=coverage.kept_seconds/coverage.recorded_seconds,
        decision_fraction_of_candidates=keep.sum()/coverage.candidates,
        fraction_candidates_correct=hits.sum()/coverage.candidates)
    assert np.isclose(row["macro_f1"],np.mean(f1))
    hierarchy=None;route=None
    if task=="hierarchical":
        gate=category(y)!=category(p)
        assert np.all(~hits[gate])
        hierarchy=dict(id=mid,windows=len(y),gate_errors=gate.sum(),gate_error_fraction=gate.mean(),
                       child_errors_with_right_gate=(~hits & ~gate).sum(),wrong_total=(~hits).sum())
    if "routed" in z:
        route=dict(id=mid,windows=len(y),noise=int(z.cluster_id.eq(-1).sum()),routed=int(z.routed.sum()),
                   fallback=int((~z.routed&keep).sum()),**route_metrics(y,p,z.routed.to_numpy(),task))
        assert route["routed"]+route["fallback"]+route["unknown"]==len(y)
    return row,classes,cells,ss,hierarchy,route

def pairs(frames,models):
    rows=[]
    for mid,r in models.items():
        base_task="multiclass" if r["task"]=="hierarchical" else r["task"]
        comparisons=[]
        for other,q in models.items():
            if other==mid or q["task"]!=base_task or q["width_s"]!=r["width_s"] or q["bundle"]!=r["bundle"]:continue
            if (q["source"]==r["source"] and q["name"]=="RF") or (
               r["task"]=="hierarchical" and q["source"]==r["source"] and q["name"]==r["name"]) or (
               r["source"]=="legacy_parameters" and q["name"]=="RF"):
                comparisons.append(other)
        for base in comparisons:
            a=frames[base];b=frames[mid]
            for col in ["session_id","group","ts","actual"]:
                assert np.array_equal(a[col],b[col])
            if r["name"]=="Hybrid":
                assert np.array_equal(a.prediction[~b.routed],b.prediction[~b.routed])
            rows.append(dict(baseline=base,alternative=mid,**paired_effect(a,a.actual,a.prediction,b.prediction,labels(base_task))))
    return rows
def main():
    lock=sealed_pass()
    cov=pd.read_csv(RESULTS/"window_coverage.csv").query("split=='test'").groupby("window_s")[
            ["kept","candidates","kept_seconds","recorded_seconds"]].sum()
    frames={};metrics=[];classes=[];cells=[];sessions=[];hier=[];routes=[]
    for mid,r in lock["models"].items():
        z=saved_prediction(mid)
        frames[mid]=z
        roles=[k for k,v in lock["selections"].items() if v==mid]
        row,cc,cm,ss,h,route=summarize(z,r,roles,cov.loc[r["width_s"]])
        metrics.append(row);classes.extend(cc);cells.extend(cm);sessions.append(ss)
        if h is not None:hier.append(h)
        if route is not None:routes.append(route)
    out=pd.DataFrame(metrics)
    assert out.id.nunique()==len(lock["models"]) and out.complete_draws.min()>200
    assert out.loc[out.model!="HDBSCAN","coverage"].eq(1).all()
    effects=pairs(frames,lock["models"])
    collisions,influence=robustness(frames,lock["models"])
    by_session=pd.concat(sessions,ignore_index=True)
    assert len(by_session)==len(out)*26
    # Equal-session and vote summaries answer different questions from per-window scores.
    csv("final_test_metrics.csv",out)
    csv("final_test_classes.csv",classes)
    csv("final_test_confusion.csv",cells)
    csv("final_test_sessions.csv",by_session)
    csv("final_test_hierarchy.csv",hier)
    csv("final_test_routing.csv",routes)
    csv("final_test_paired.csv",effects)
    csv("final_test_collision_sensitivity.csv",collisions)
    csv("final_test_group_influence.csv",influence)
    choices=out[out.id.isin([*lock["selections"].values(),"legacy_binary_RF_A30","multiclass_RF_ABCD30","binary_RF_ABCD30"])]
    print(choices[["id","selected_for","windows","correct","accuracy","balanced_accuracy","macro_f1","macro_f1_low",
          "macro_f1_high","complete_draws","mean_session_accuracy","session_vote_accuracy"]].to_string(index=False))
    print(pd.DataFrame(classes).loc[lambda v:v.id==lock["selections"]["application"]].to_string(index=False))
if __name__=="__main__":main()
