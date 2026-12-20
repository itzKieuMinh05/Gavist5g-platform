from study import *
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import roc_auc_score,precision_recall_fscore_support
from learners import Density,HDB,choose_route
from records import category
def probs(m,x):return m.learner.predict_proba(m.transform(x))
def item(m,x):
    p=probs(m,x);return m.classes_[p.argmax(axis=1)],p.max(axis=1)
def calibrate(m,x,y):
    p,c=item(m,x);return IsotonicRegression(out_of_bounds="clip").fit(c,p==y)
def adaptive():
    sec=pd.read_parquet(DATA/"seconds_development.parquet");M=manifest().set_index("session_id");frames=[];xx={w:[] for w in (10,30,60)}
    for sid,g in sec.groupby("session_id",sort=True):
        t,x,r,_=align(g,60);frames.extend(dict(session_id=sid,group=M.loc[sid,"group"],fold=int(M.loc[sid,"cv_fold"]),application=M.loc[sid,"application"],ts=b,n10=n1,n30=n2,n60=n3) for b,n1,n2,n3 in zip(t,*[np.isfinite(x[:,:w]).sum(1) for w in xx]))
        for w in xx:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore");xx[w].append(compute(x[:,:w],r[:,:w])[:,[names.index(n) for n in blocks["bw_time"]]])
    d=pd.DataFrame(frames);xx={w:np.vstack(v) for w,v in xx.items()};rows=[];y=d.application.to_numpy();tic=perf_counter()
    for k in range(4):
        va=np.flatnonzero(d.fold==k);cal=(k+1)%4
        decisions={};confidence={};times={}
        for w in [10,30,60]:
            count=d["n"+str(w)].to_numpy();train=(d.fold!=k)&(d.fold!=cal)&(count>0);c=(d.fold==cal)&(count>0);use=count[va]>0
            for task in (["multi","binary"] if w==10 else ["multi"]):
                yy=y if task=="multi" else category(y);m=fit(xx[w][train],yy[train]);iso=calibrate(m,xx[w][c],yy[c]); pred=np.full(len(va),"Unknown",object);conf=np.zeros(len(va))
                tm=perf_counter();pred[use],raw=item(m,xx[w][va[use]]);conf[use]=iso.predict(raw);times[w,task]=1000*(perf_counter()-tm)/max(1,use.sum())
                decisions[w,task]=pred;confidence[w,task]=conf
        for ix,i in enumerate(va):
            if not d.n60.iloc[i]:continue
            early=decisions[10,"binary"][ix] if confidence[10,"binary"][ix]>=.9 else "Unknown"
            for label,w in [("fixed10",10),("fixed30",30),("fixed60",60),("adaptive",30 if confidence[30,"multi"][ix]>=.9 else 60)]:
                p=decisions[w,"multi"][ix];first=(10 if early!="Unknown" and label=="adaptive" else w) if p!="Unknown" or (early!="Unknown" and label=="adaptive") else np.nan
                cost=times[w,"multi"]+(times[10,"binary"]+(times[30,"multi"] if w==60 else 0) if label=="adaptive" else 0)
                rows.append(dict(strategy=label,fold=k,application=y[i],prediction=p,duration=w,first_prediction=first,early_binary=early if label=="adaptive" else "",revised=int(label=="adaptive" and early!="Unknown" and category([p])[0]!=early),batch_model_compute_ms=cost))
    z=pd.DataFrame(rows);out("adaptive_decisions",z);out("adaptive_routing_distribution",z.groupby(["strategy","duration","early_binary"]).size().reset_index(name="windows"))
    def summary(g):
        keep=g.prediction!="Unknown";return dict(windows=len(g),coverage=keep.mean(),rejection=1-keep.mean(),correct_yield=(g.application==g.prediction).mean(),accuracy=(g.application[keep]==g.prediction[keep]).mean(),macro_f1=score(g.application,g.prediction),mean_observation_s=g.duration.mean(),p95_observation_s=g.duration.quantile(.95),first_prediction_s=g.first_prediction.mean(),revision_rate=g.revised.sum()/max(1,g.early_binary.isin(BINARY).sum()),compute_ms=g.batch_model_compute_ms.mean())
    for filename,keys in [("adaptive_window_comparison",["strategy"]),("adaptive_per_class",["strategy","application"])]:
        out(filename,[dict(zip(keys,k if isinstance(k,tuple) else [k]),**summary(g)) for k,g in z.groupby(keys)])
    out("observation_latency_comparison",z.groupby("strategy").agg(mean_s=("duration","mean"),p95_s=("duration",lambda x:x.quantile(.95)),first_s=("first_prediction","mean"),model_compute_ms=("batch_model_compute_ms","mean")).reset_index())
    print("G seconds",perf_counter()-tic)
def openset():
    tic=perf_counter();d=versions(frame(60),"V2").query("obs>0");x=d[blocks["bw_time"]].to_numpy();y=d.application.to_numpy();fold=d.cv_fold.to_numpy();rows=[];thresholds=[]
    for ui,u in enumerate(APPS):
        for k in range(4):
            proxy=APPS[(ui+1)%7];cal=(k+1)%4;tr=(fold!=k)&(fold!=cal)&(y!=u);va=fold==k;c=(fold==cal)&(y!=u)
            # Entire groups of the held application are removed from learning/calibration.
            suspect=set(d.group[y==u]);tr&=~d.group.isin(suspect).to_numpy();c&=~d.group.isin(suspect).to_numpy()
            train_proxy=tr&~d.group.isin(set(d.group[y==proxy])).to_numpy()
            def signals(mask,target):
                m=fit(x[mask],y[mask]);h=Density(HDB,1500).fit(x[mask]);rules=h.rules(y[mask]);t0=perf_counter();p,cf=item(m,x[target]);t1=perf_counter();proj=h.project(x[target]);hp=choose_route(proj,rules,dict(purity=.85,membership=.0));strength=np.where(hp=="Unknown",0,proj[1]);t2=perf_counter()
                return p,cf,hp,strength,(t1-t0)*1000/target.sum(),(t2-t1)*1000/target.sum()
            pc,cc,hc,sc,_,_=signals(train_proxy,c);pv,cv,hv,sv,rfms,hms=signals(tr,va)
            # Calibration and threshold estimation are separate groups via cross-fitting on calibration groups.
            cg=d.group[c].to_numpy();unique=sorted(set(cg));left=np.isin(cg,unique[::2]);assert left.any() and (~left).any()
            iso=IsotonicRegression(out_of_bounds="clip").fit(cc[left],pc[left]==y[c][left])
            for model,cs,vs,labels,ms in [("RF",cc,cv,pv,rfms),("calibrated_RF",iso.predict(cc),iso.predict(cv),pv,rfms),("HDBSCAN",sc,sv,hv,hms),("Hybrid",np.maximum(sc,cc),np.maximum(sv,cv),np.where(sv>cv,hv,pv),rfms+hms)]:
                opts=np.unique(np.r_[.000001,np.quantile(cs[~left],np.linspace(0,1,21)),1])
                def detect(th):return f1_score(y[c][~left]==proxy,cs[~left]<th,zero_division=0)
                th=max(opts,key=lambda t:(detect(t),-t));pred=np.where(vs<th,"Unknown",labels)
                thresholds.append(dict(unknown=u,proxy=proxy,fold=k,model=model,threshold=th,proxy_f1=detect(th),proxy_positive_tuning=int((y[c][~left]==proxy).sum())))
                rows.extend(dict(unknown=u,fold=k,model=model,actual=a,prediction=b,unknown_score=1-s,ms=ms) for a,b,s in zip(y[va],pred,vs))
        print("H",u,flush=True)
    z=pd.DataFrame(rows);out("rejection_threshold_analysis",thresholds);metrics=[]
    for (u,m),g in z.groupby(["unknown","model"]):
        positive=g.actual==u;ab=g.prediction=="Unknown";pr,rc,f,_=precision_recall_fscore_support(positive,ab,average="binary",zero_division=0)
        metrics.append(dict(unknown=u,model=m,known_macro_f1=score(g.actual[~positive],g.prediction[~positive]),unknown_precision=pr,unknown_recall=rc,unknown_f1=f,false_acceptance=1-rc,false_rejection=ab[~positive].mean(),auroc=roc_auc_score(positive,g.unknown_score),coverage=1-ab.mean(),batch_ms_per_window=g.ms.mean()))
    out("open_set_evaluation",metrics);out("unknown_detection_metrics",pd.DataFrame(metrics).groupby("model").mean(numeric_only=True).reset_index());print("H seconds",perf_counter()-tic)
if __name__=="__main__":adaptive();openset()
