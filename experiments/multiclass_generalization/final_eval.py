import cv
from models import *
choices=json.loads(Path('selection.json').read_text())
assert len(read('cross_validation_results'))==80
def aggregate(preds):
    out=[]
    for (n,name),a in preds.groupby(['features','model']):
        mats=np.stack([confusion_matrix(g.y,g.p,labels=list(range(7))+[-1])[:-1] for _,g in a.groupby('related')])
        rng=np.random.default_rng(S)
        size=len(mats)
        draws=mats[rng.integers(size,size=(2000,size))].sum(1)
        support=draws.sum(2)
        tp=np.diagonal(draws,axis1=1,axis2=2)
        acc=tp.sum(1)/support.sum(1)
        ok=(support>0).all(1)
        f=(2*tp/np.maximum(1,support+draws[:,:,:7].sum(1))).mean(1)
        lo,hi=np.quantile(acc,[.025,.975])
        fl,fh=np.quantile(f[ok],[.025,.975])
        out.append(dict(features=n,model=name,groups=size,complete_draws=sum(ok),acc_lo=lo,acc_hi=hi,f1_lo=fl,f1_hi=fh))
        save(pd.DataFrame(mats.sum(0),columns=labels+['abstain']).assign(truth=labels),f'confusion_{n}_{name}')
    return pd.DataFrame(out)
z=load()
t,v=partition(z,5)
for n in (19,15):
    cfg=json.loads(Path(f'config_{n}_5.json').read_text())
    cv.evaluate(t,v,5,n,cfg,'test',True)
    print('final',n,flush=True)
for key,rows in [('test_results',cv.metrics),('test_classes',cv.classes),('test_routing',cv.routes),('test_predictions',pd.concat(cv.preds))]:
    save(rows,key)
for k,k2 in [('per_class_metrics','test_classes'),('hybrid_routing_metrics','test_routing')]:
    save(pd.concat([read(k).query("stage=='cv'"),read(k2)]),k)
summary=read('cross_validation_results').groupby(['features','model']).agg(train_accuracy=('train_acc','mean'),train_f1=('train_f1','mean'),cv_accuracy=('accuracy','mean'),accuracy_sd=('accuracy','std'),cv_f1=('f1','mean'),f1_sd=('f1','std'),gap=('gap','mean'),fit_s=('fit_s','mean'),ms_window=('ms_window','mean')).reset_index()
summary['selected']=[choices[str(n)]==name for n,name in zip(summary.features,summary.model)]
summary=summary.merge(read('test_results')[['features','model','accuracy','f1','accepted','train_acc','train_f1']].rename(columns={'accuracy':'test_acc','f1':'test_f1','train_acc':'refit_acc','train_f1':'refit_f1'})).merge(aggregate(pd.concat(cv.preds)))
save(summary,'model_comparison')
# Secondary windows: the same fixed RF as controls, never selected on holdout.
from sklearn.ensemble import RandomForestClassifier
cov=read('coverage_by_session')
records=[]
def coverage(w,stage,n,name,pred):
    g=cov[(cov.width==w)&(cov.partition==stage)]
    for app in ['ALL']+labels:
        u=g if app=='ALL' else g[g.application==app]
        a=pred[pred.session_id.isin(u.session_id)]
        assert len(a)==u.valid.sum()
        correct=sum(a.y==a.p);candidate=u.candidate.sum()
        records.append(dict(width=w,partition=stage,features=n,model=name,application=app,sessions=len(u),groups=u.related.nunique(),events=u.events.sum(),candidate=candidate,empty=u['empty'].sum(),excluded=u.excluded.sum(),valid=len(a),coverage=len(a)/candidate,decision_coverage=sum(a.p>=0)/candidate,correct=correct,accuracy=correct/len(a),correct_yield=correct/candidate))
for stage,file in [('development','predictions'),('test','test_predictions')]:
    for (n,name),a in read(file).groupby(['features','model']):coverage(30,stage,n,name,a)
for w in [10,30,60]:
    z=load(w)
    for n in [19,15]:
        results=[]
        for i in range(6):
            a,b=partition(z,i)
            c=dict(n_estimators=32,max_depth=8,min_samples_leaf=5,min_samples_split=10,max_features='sqrt',class_weight='balanced')
            p=predict((build('RF',c,a,n),None),mat(b,n))
            frame=b[['session_id','y']].assign(p=p)
            if i<5:results.append(frame)
            else:coverage(w,'test',n,'RF-fixed',frame)
        coverage(w,'development',n,'RF-fixed',pd.concat(results))
save(records,'coverage_metrics')
# Legacy diagnostic only after the new study is locked.
raw=build_window_dataset(pd.read_csv(data),30)
raw=raw.merge(man[['session_id','related']],validate='many_to_one')
raw['y']=pd.Categorical(raw.application,categories=labels).codes
a,b=stratified_session_split(raw)
oldtrain,oldval=raw.iloc[a],raw.iloc[b]
rows=[]
for policy in ['original','purge_related']:
    u=oldtrain if policy=='original' else oldtrain[~oldtrain.related.isin(oldval.related)]
    for n in [19,15]:
        for name,c in [('RF',dict(n_estimators=100,max_depth=12,class_weight='balanced')),('LGBM',dict(n_estimators=250,learning_rate=.06,num_leaves=31))]:
            model=build(name,c,u,n)
            p=predict((model,None),mat(oldval,n))
            acc,f=score(oldval.y,p)
            rows.append(dict(protocol=policy,features=n,model=name,train=len(u),test=len(b),shared=len(set(u.related)&set(oldval.related)),accuracy=acc,f1=f))
            save(rows,'legacy_replay')
