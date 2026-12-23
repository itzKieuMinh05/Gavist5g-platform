from models import *
# Fixed control. No use of outer scores to tune these comparisons.
c=dict(n_estimators=32,max_depth=8,min_samples_leaf=5,min_samples_split=10,max_features='sqrt',class_weight='balanced')
rows=[];opens=[];collisions=[]
for w in [30,10,60]:
    z=load(w)
    for n in [19,15]:
        codes=pd.util.hash_pandas_object(pd.DataFrame(mat(z,n)),index=False)
        mask=z.groupby(codes).related.transform('nunique')>1
        collisions.append(dict(width=w,features=n,cross_group_rows=mask.sum(),cross_partition_rows=(z.groupby(codes).partition.transform('nunique')>1).sum()))
        for i in range(5):
            t,v=partition(z,i)
            def run(tag,a,b,k=7):
                model=build('RF',c,a,n)
                p=predict((model,None),mat(b,n))
                acc,f=score(b.y,p,k)
                rows.append(dict(width=w,features=n,outer=i,control=tag,train_groups=a.related.nunique(),train_sessions=a.session_id.nunique(),valid_windows=len(b),accuracy=acc,f1=f,correct=sum(p==b.y)))
            run('all',t,v)
            if w!=30:continue
            for name in ['Crave','YouTube','both']:
                def keep(g):
                    return g[~(g.conflict&((g.application==name)|(name=='both')))]
                a,b=keep(t),keep(v)
                if name=='YouTube':run('omit_'+name,a,b)
                else:
                    a=a.assign(y=a.y-1);b=b.assign(y=b.y-1)
                    run('omit_'+name,a,b,6)
            # Compare training policies on the identical non-conflicting support.
            for tag,train in [('retained',t),('removed',t[~t.conflict])]:
                b=v[~v.conflict]
                model=build('RF',c,train,n)
                p=predict((model,None),mat(b,n))
                acc,f=score(b.y-1,p-1,6)
                rows.append(dict(width=w,features=n,outer=i,control='common_'+tag,train_groups=train.related.nunique(),train_sessions=train.session_id.nunique(),valid_windows=len(b),accuracy=acc,f1=f,correct=sum(p==b.y)))
            for frac in [.4,.7]:
                gs=set()
                for _,u in t.groupby('application'):
                    ids=u.related.unique()
                    gs.update(np.random.default_rng(S).permutation(ids)[:int(np.ceil(frac*len(ids)))])
                run('curve_'+str(frac),t[t.related.isin(gs)],v)
            def qos(g):return g.assign(y=pd.Categorical(g.qos_profile,categories=sorted(z.qos_profile.unique())).codes)
            run('qos',qos(t),qos(v),3)
            if n==19:
                for label in range(7):
                    # Purge even known siblings of a withheld label.
                    a=t[~t.related.isin(t.loc[t.y==label,'related'])]
                    if a.y.nunique()!=6:
                        opens.append(dict(outer=i,unseen=labels[label],status='insufficient classes after purge'))
                        continue
                    h=build('HDBSCAN',hd[0],a,n)
                    base=build('RF',c,a,n)
                    x=mat(v,n)
                    p,_,reject=predict((base,h),x,True)
                    for method,r,guess in [('H+RF',reject,p),('RF',base[1].predict_proba(clean(x,base[0])).max(1)<.85,predict((base,None),x))]:
                        u=v.y.values==label
                        opens.append(dict(outer=i,unseen=labels[label],model=method,status='ok',unknown=sum(u),known=sum(~u),tp=sum(u&r),fp=sum(~u&r),known_correct=sum(~u&~r&(guess==v.y.values))))
            save(rows,'controls')
            save(opens,'open_set')
            print(w,n,i,flush=True)
    save(rows,'controls')
    save(collisions,'collisions')
