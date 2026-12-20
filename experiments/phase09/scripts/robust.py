from study import *
from sklearn.metrics import precision_recall_fscore_support
from learners import Density,HDB,choose_route
from uncertainty import intervals
from itertools import combinations
import time
def main():
    tic=perf_counter();a=frame(60);d=versions(a,"V2").query("obs>0").reset_index(drop=True)
    version=[];sensitivity=[];abl=[];rob=[];importance=[];models=[];classes=[];routes=[];dis=[];nested=[];regs=[];learn=[];domains=[];sessions=[]
    for v in ["V1","V2","V3"]:
        s=versions(a,v).query("obs>0");p,l=cv(s,names)
        version.append(dict(version=v,sessions=s.session_id.nunique(),groups=s.group.nunique(),classes=s.application.nunique(),windows=len(s),accuracy=(s.application==p).mean(),macro_f1=score(s.application,p)))
        common=~s.conflict
        sensitivity.append(dict(version=v,clean_windows=common.sum(),macro_f1_on_common_six=score(s.application[common],p[common]),accuracy=(s.application[common]==p[common]).mean()))
    out("dataset_version_comparison",version);out("label_conflict_sensitivity",sensitivity)
    out("feature_registry",[dict(feature=n,group=("bandwidth" if n in bw else "RTT" if n in rtt else "missingness" if n in density else "temporal"),units="ms" if n in rtt or n=="rtt_mean_abs_delta_ms" else "see feature_spec.md",density_proxy=n in density) for n in names])
    for k,cols in blocks.items():
        p,l=cv(d,cols);abl.append(dict(block=k,n_features=len(cols),macro_f1=score(d.application,p),accuracy=(d.application==p).mean(),mean_fold_f1=np.mean([i["validation_f1"] for i in l])))
        for dimension,values in [("density",np.where(d.obs>=20,"dense","sparse")),("period",d.first_time.str[:7]),("application",d.application),("scope",d.scope),("operator",d.access_operator)]:
            for label,ix in d.groupby(values).indices.items():
                y=d.application.iloc[ix];rob.append(dict(block=k,dimension=dimension,label=label,windows=len(ix),groups=d.group.iloc[ix].nunique(),accuracy=(y==p[ix]).mean(),f1_present=score(y,p[ix])))
    out("missingness_ablation",abl);out("feature_robustness",rob)
    inner=old("inner_folds");preds={};truth=d.application.to_numpy();x=d[names].to_numpy()
    paramsets={"RF":[rf,dict(rf,n_estimators=48,max_depth=8,min_samples_leaf=6,min_samples_split=12,max_features=.65,max_samples=.65,class_weight="balanced")],"LightGBM":GRID["LightGBM"],"XGBoost":GRID["XGBoost"]}
    def inner_masks(k,tr):
        mapping=inner[inner.outer_fold==k].set_index("session_id").inner_fold
        codes=d.session_id.iloc[tr].map(mapping).to_numpy();assert np.isfinite(codes).all()
        for f in sorted(set(codes)):
            i=tr[codes!=f];j=tr[codes==f];assert not set(d.group.iloc[i])&set(d.group.iloc[j]);yield i,j
    for k in range(4):
        tr=np.where(d.cv_fold!=k)[0];va=np.where(d.cv_fold==k)[0]
        test=x[va];y=truth[va];train=x[tr]
        pp={};fitted={}
        for model in ["Dummy","Logistic","DecisionTree","RF","XGBoost","LightGBM","KNN"]:
            params=paramsets.get(model,[GRID[model][0]])
            ranks=[]
            for num,cfg in enumerate(params):
                scores=[score(truth[j],fit(x[i],truth[i],model,cfg).predict(x[j])) for i,j in inner_masks(k,tr)] if len(params)>1 else []
                ranks.append(np.mean(scores) if scores else 0)
                if scores:regs.append(dict(outer_fold=k,model=model,config=json.dumps(cfg),inner_mean=np.mean(scores),inner_sd=np.std(scores,ddof=1)))
            chosen=params[np.argmax(ranks)];m=fit(train,truth[tr],model,chosen);fitted[model]=m;pp[model]=m.predict(test)
            nested.append(dict(fold=k,model=model,config=json.dumps(chosen),train_macro_f1=score(truth[tr],m.predict(train)),validation_macro_f1=score(y,pp[model])))
            if model=="RF":
                importance.extend(dict(fold=k,feature=n,importance=float(v),method="train impurity") for n,v in zip(names,m.learner.feature_importances_))
        scores=[[] for _ in ROUTES]
        def project(i,j):
            m=Density(HDB,2000).fit(x[i]);return m.project(x[j]),m.rules(truth[i])
        for i,j in inner_masks(k,tr):
            proj,rules=project(i,j);fallback=fit(x[i],truth[i]).predict(x[j])
            for idx,rule in enumerate(ROUTES):
                c=choose_route(proj,rules,rule);scores[idx].append(score(truth[j],np.where(c=="Unknown",fallback,c)))
        rule=ROUTES[np.argmax(np.mean(scores,axis=1))];proj,rules=project(tr,va);c=choose_route(proj,rules,rule)
        base=fit(train,truth[tr]).predict(test);pp["RF_fixed"]=base;pp["HDBSCAN"]=c;pp["Hybrid"]=np.where(c=="Unknown",base,c)
        changed=pp["Hybrid"]!=base
        routes.append(dict(fold=k,rule=json.dumps(rule),routed=int((c!="Unknown").sum()),changed=int(changed.sum()),improved=int(((pp["Hybrid"]==y)&changed).sum()),lost=int(((base==y)&changed).sum()),windows=len(y)))
        for model,p in pp.items():
            if model not in preds:preds[model]=np.empty(len(d),object)
            preds[model][va]=p
        for frac in [.25,.5,.75,1]:
            groups=d.group.iloc[tr].unique().copy();np.random.default_rng(42+k).shuffle(groups);i=tr[d.group.iloc[tr].isin(groups[:max(1,round(frac*len(groups)))])]
            if len(set(truth[i]))<7:
                for label in sorted(set(truth[tr])-set(truth[i])):
                    add=d.group.iloc[tr[truth[tr]==label][0]];i=np.union1d(i,tr[d.group.iloc[tr]==add])
            m=fit(x[i],truth[i]);learn.append(dict(fold=k,fraction=frac,groups=d.group.iloc[i].nunique(),sessions=d.session_id.iloc[i].nunique(),train_f1=score(truth[i],m.predict(x[i])),validation_f1=score(y,m.predict(test))))
        print("F fold",k,flush=True)
    (R/"confusion_matrices").mkdir(exist_ok=True)
    for model,p in preds.items():
        ci=intervals(d,truth,p,APPS)
        folds=[score(truth[d.cv_fold==i],p[d.cv_fold==i]) for i in range(4)]
        models.append(dict(model=model,macro_f1=score(truth,p),mean_fold_f1=np.mean(folds),sd_fold_f1=np.std(folds,ddof=1),coverage=(p!="Unknown").mean(),accuracy=(p==truth).mean(),**{k:v for k,v in ci.items() if k not in ["accuracy","macro_f1","coverage"]}))
        pr,re,f,s=precision_recall_fscore_support(truth,p,labels=APPS,zero_division=0)
        classes.extend(dict(model=model,application=a,precision=b,recall=c,f1=u,support=v) for a,b,c,u,v in zip(APPS,pr,re,f,s))
        pd.crosstab(truth,p).to_csv(R/"confusion_matrices"/(model+".csv"))
        for sid,ix in d.groupby("session_id").indices.items():sessions.append(dict(model=model,session_id=sid,application=truth[ix[0]],accuracy=(truth[ix]==p[ix]).mean(),windows=len(ix)))
    out("multiclass_model_comparison",models);out("per_class_metrics",classes);out("session_performance",sessions);out("hybrid_routing_analysis",routes)
    out("model_prediction_disagreement",[dict(left=a,right=b,changed=(preds[a]!=preds[b]).sum(),windows=len(d)) for a,b in combinations(preds,2)])
    out("regularization_comparison",regs);out("grouped_nested_cv",nested);out("learning_curve_by_session",learn);out("feature_importance",importance)
    g=pd.DataFrame(nested);out("overfitting_analysis",g.assign(gap=g.train_macro_f1-g.validation_macro_f1))
    for dim,values in [("time",np.where(d.first_time<"2024-08","early","late")),("scope",d.scope),("country",d.access_country),("operator",d.access_operator),("group",d.group)]:
        for value in sorted(set(values)):
            if dim=="time" and value=="early":continue
            va=np.asarray(values==value);tr=~d.group.isin(d.group[va]).to_numpy();common=set(truth[va])&set(truth[tr]);mask=va&np.isin(truth,list(common))
            for b in (["no_density","bw_time"] if dim!="group" else ["full"]):
                if not common or len(set(truth[tr]))<2:continue
                xx=d[blocks[b]].to_numpy();p=fit(xx[tr],truth[tr]).predict(xx[mask])
                domains.append(dict(domain=dim,held=value,features=b,test_groups=d.group[mask].nunique(),windows=mask.sum(),excluded_no_train_class=va.sum()-mask.sum(),eval_labels="|".join(sorted(common)),absent="|".join(sorted(set(APPS)-common)),macro_f1_present=score(truth[mask],p),accuracy=(truth[mask]==p).mean()))
    df=pd.DataFrame(domains);out("domain_generalization",df);out("temporal_generalization",df[df.domain=="time"])
    print("CDEF elapsed",perf_counter()-tic)
if __name__=="__main__":main()
