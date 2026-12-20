from study import *
from uncertainty import intervals
from records import category
from threadpoolctl import threadpool_limits
from sklearn.metrics import precision_recall_fscore_support
def main():
    tic=perf_counter();rows=[];by=[];meta={}
    configs=[("fast_binary",10,"bandwidth","binary","XGBoost"),("fast_application",30,"bw_time","multiclass","RF"),("online_application",60,"bw_time","multiclass","RF"),("offline_application",60,"full","multiclass","RF")]
    for key,w,b,task,model in configs:
        a=versions(frame(w),"V2");d=a[a.obs>0];x=d[blocks[b]].to_numpy();y=(d.category if task=="binary" else d.application).to_numpy();p=np.empty(len(d),object);train=[];valid=[]
        for k in range(4):
            v=d.cv_fold==k;m=fit(x[~v],y[~v],model);p[v]=m.predict(x[v]);valid.append(score(y[v],p[v]));train.append(score(y[~v],m.predict(x[~v])))
        ci=intervals(d,y,p,sorted(set(y)))
        rows.append(dict(candidate=key,task=task,window_s=w,features=b,f1=score(y,p),accuracy=(p==y).mean(),mean_grouped_cv=np.mean(valid),sd_grouped_cv=np.std(valid,ddof=1),mean_train=np.mean(train),gap=np.mean(train)-np.mean(valid),coverage=len(d)/len(a),nonempty_coverage=1,yield_correct=(y==p).sum()/len(a),**ci))
        pr,re,fs,support=precision_recall_fscore_support(y,p,labels=sorted(set(y)),zero_division=0)
        by.extend(dict(candidate=key,label=n,precision=i,recall=j,f1=f,support=s) for n,i,j,f,s in zip(sorted(set(y)),pr,re,fs,support))
        m=fit(x,y,model);path=P/"models"/(key+".joblib");assert not path.exists();joblib.dump(m,path,compress=3)
        meta[key]=dict(width=w,task=task,features=blocks[b],model=model,parameters=m.params,version="V2",min_observed=1,groups=76,artifact_sha256=sha(path))
    out("candidate_validation",rows);out("candidate_classes",by)
    save(P/"configs"/"candidate_lock.json",dict(utc=now(),seed=42,candidates=meta,snapshot_sha256=sha(SNAP),historical_test_runs=0,priority="Nonempty coverage; live features must be available at decision time; evaluate accuracy and latency within task."))
    print("K seconds",perf_counter()-tic)
if __name__=="__main__":
    with threadpool_limits(1):main()
