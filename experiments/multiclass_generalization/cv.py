from models import *
history=[];metrics=[];routes=[];classes=[];preds=[]
def evaluate(t,v,i,n,config,stage,artifacts=False):
    models={};times={}
    for name in names:
        if name.startswith('H+'):
            elapsed=times['HDBSCAN']+times[name[2:]]
        else:
            start=clock()
            models[name]=build(name,config.get(name,{}),t,n)
            elapsed=times[name]=clock()-start
        pair=bundle(models,name)
        if artifacts:Path(f'{name}_{n}.pkl').write_bytes(pickle.dumps(pair))
        tr=predict(pair,mat(t,n))
        x=mat(v,n)
        start=clock()
        p,exit_mask,reject=predict(pair,x,True)
        ms=(clock()-start)*1000/len(v)
        y=v.y.values
        acc,f=score(y,p)
        ta,tf=score(t.y,tr)
        key=dict(stage=stage,outer=i,features=n,model=name)
        metrics.append(dict(**key,train_acc=ta,train_f1=tf,accuracy=acc,f1=f,gap=tf-f,fit_s=elapsed,ms_window=ms,accepted=np.mean(p>=0),bytes=len(pickle.dumps(pair))))
        preds.append(v[['session_id','window_id','related','y']].assign(**key,p=p))
        pr,re,fs,support=precision_recall_fscore_support(y,p,labels=range(7),zero_division=0)
        for a,b,c,d,e in zip(labels,pr,re,fs,support):
            classes.append(dict(**key,application=a,precision=b,recall=c,f1=d,support=e))
        if name.startswith('H+'):
            base=predict((pair[0],None),x)
            routes.append(dict(**key,windows=len(v),early=exit_mask.mean(),changed=sum(base!=p),fixed=sum((base!=y)&(p==y)),harmed=sum((base==y)&(p!=y)),unknown_rate=reject.mean(),delta_accuracy=acc-score(y,base)[0],delta_f1=f-score(y,base)[1],overhead_ms=ms-next(r['ms_window'] for r in metrics[::-1] if r['model']==name[2:])))
def flush():
    for rows,k in [(history,'hyperparameter_results'),(metrics,'cross_validation_results'),(classes,'per_class_metrics'),(routes,'hybrid_routing_metrics'),(pd.concat(preds),'predictions')]:save(rows,k)
if __name__=='__main__':
    z=load()
    for n in [19,15]:
        for i in range(6):
            t,v=partition(z,i)
            print('nested',n,i,flush=True)
            c=tune(t,i,n,history)
            Path(f'config_{n}_{i}.json').write_text(json.dumps(c,indent=2))
            if i<5:evaluate(t,v,i,n,c,'cv')
            flush()
    frame=pd.DataFrame(metrics)
    choices={}
    for n in [19,15]:
        a=frame[(frame.features==n)&(frame.model!='HDBSCAN')].groupby('model').agg(mean=('f1','mean'),sd=('f1','std'),gap=('gap','mean'),size=('bytes','mean'),lat=('ms_window','mean'))
        pcs=pd.DataFrame(classes).query('features==@n').groupby(['model','application'])[['recall','f1']].mean().groupby(level=0).min()
        a=a.join(pcs)
        pool=a[a['mean']>=a['mean'].max()-.005].copy()
        pool['risk']=pool.sd+pool.gap.clip(lower=0)-.1*(pool.recall+pool.f1)
        viable=pool[pool.risk<=pool.risk.min()+.01].copy()
        viable['hybrid']=viable.index.str.startswith('H+')
        choices[n]=viable.sort_values(['hybrid','size','lat']).index[0]
    Path('selection.json').write_text(json.dumps(choices))
    print('selection frozen',choices)
