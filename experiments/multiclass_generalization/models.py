from common import *
import lightgbm as lgb,hdbscan,psutil
from sklearn.ensemble import RandomForestClassifier,HistGradientBoostingClassifier
from sklearn.metrics import precision_recall_fscore_support,confusion_matrix
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier
warnings.filterwarnings('ignore',category=FutureWarning)
warnings.filterwarnings('ignore',message='X does not have valid feature names.*')
for path,digest in json.loads(Path('lock.json').read_text()).items():assert sha(path)==digest
man=read('split_manifest')
labels=sorted(man.application.unique())
def load(w=30):
    z=pd.read_pickle(str(w)+'.pkl').merge(man[['session_id','outer']+['inner'+str(i) for i in range(6)]],validate='many_to_one')
    z['y']=pd.Categorical(z.application,categories=labels).codes
    return z
def mat(z,n):
    return z[[f for f in F if n==19 or not f.startswith('artt')]].to_numpy(float)
def clean(x,med):
    return np.where(np.isfinite(x),x,med)
def score(y,p,k=7):
    c=confusion_matrix(y,p,labels=list(range(k))+[-1])[:-1]
    tp=c.diagonal()
    return float(tp.sum()/len(y)),float(np.mean(2*tp/np.maximum(1,c.sum(1)+c[:,:k].sum(0))))
rf=[dict(zip(('n_estimators','max_depth','min_samples_leaf','min_samples_split','max_features','class_weight'),v)) for v in
[(32,4,20,20,'sqrt',None),(64,6,10,10,.5,'balanced'),(128,8,5,5,'sqrt','balanced'),(64,12,2,5,.5,None)]]
lg=[dict(zip(('num_leaves','max_depth','min_child_samples','learning_rate','n_estimators','reg_alpha','reg_lambda','subsample','colsample_bytree'),v)) for v in
[(12,4,60,.09,75,1,4,.75,.7),(24,6,30,.06,120,.2,2,.85,.85),(31,8,15,.08,90,0,1,.9,.95)]]
hd=[dict(size=40,samples=8,method='leaf',strength=.7,purity=.9),dict(size=80,samples=15,method='eom',strength=.85,purity=.97)]
grids={'RF':rf,'LGBM':lg,'HDBSCAN':hd}
names=['RF','LGBM','HDBSCAN','H+RF','H+LGBM','XGB','CatBoost','HistGB']
def fit(name,c,x,y,groups,val=None):
    med=np.nan_to_num(np.nanmedian(x,axis=0))
    x=clean(x,med)
    if name=='HDBSCAN':
        sc=StandardScaler().fit(x)
        idx=np.random.default_rng(S).permutation(len(x))[:1800]
        h=hdbscan.HDBSCAN(min_cluster_size=c['size'],min_samples=c['samples'],cluster_selection_method=c['method'],prediction_data=True,core_dist_n_jobs=1).fit(sc.transform(x[idx]))
        mapping={}
        for j in set(h.labels_)-{-1}:
            ii=idx[(h.labels_==j)&(h.probabilities_>=c['strength'])]
            if len(set(groups[ii]))<2:continue
            counts=np.bincount(y[ii])
            if counts.max()/len(ii)>=c['purity']:mapping[j]=counts.argmax()
        return (med,sc,h,mapping,c['strength'])
    if name=='RF':model=RandomForestClassifier(**c,n_jobs=1,random_state=S)
    if name=='LGBM':model=lgb.LGBMClassifier(**c,subsample_freq=1,class_weight='balanced',random_state=S,n_jobs=1,verbosity=-1,deterministic=True,force_col_wise=True)
    if name=='HistGB':model=HistGradientBoostingClassifier(max_iter=70,max_leaf_nodes=15,l2_regularization=2,early_stopping=False,random_state=S)
    if name=='XGB':model=XGBClassifier(n_estimators=80,max_depth=5,learning_rate=.09,n_jobs=1,random_state=S,tree_method='hist')
    if name=='CatBoost':
        from catboost import CatBoostClassifier
        model=CatBoostClassifier(iterations=100,learning_rate=.1,depth=5,thread_count=1,random_seed=S,verbose=False,allow_writing_files=False)
    opts={}
    if val is not None:
        opts=dict(eval_set=[(clean(val[0],med),val[1])],callbacks=[lgb.early_stopping(10,verbose=False)])
    return med,model.fit(x,y,**opts)
def route(h,x):
    med,sc,model,mapping,thr=h
    j,s=hdbscan.approximate_predict(model,sc.transform(clean(x,med)))
    return np.array([mapping.get(k,-1) if prob>=thr else -1 for k,prob in zip(j,s)],int),j==-1
def predict(bundle,x,details=False):
    base,h=bundle
    pred,out=route(h,x) if h else (np.full(len(x),-1),np.zeros(len(x),bool))
    need=pred<0
    reject=np.zeros(len(x),bool)
    if base and need.any():
        med,clf=base
        proba=clf.predict_proba(clean(x[need],med))
        pred[need]=clf.classes_[proba.argmax(1)]
        reject[need]=out[need]&(proba.max(1)<.85)
    return (pred,~need,reject) if details else pred
def bundle(models,name):
    return (models.get(name.replace('H+','')),models['HDBSCAN'] if name.startswith('H+') else None) if name!='HDBSCAN' else (None,models[name])
def partition(z,i):
    dev=z[z.partition=='development']
    t,v=(dev[dev.outer!=i],dev[dev.outer==i]) if i<5 else (dev,z[z.partition=='test'])
    assert not set(t.related)&set(v.related)
    return t,v
def build(name,c,t,n):
    return fit(name,c,mat(t,n),t.y.values,t.related.values)
def tune(t,i,n,history):
    chosen={}
    for name,grid in grids.items():
        ranks=[]
        for j,c in enumerate(grid):
            values=[];iters=[]
            for l in range(3):
                mask=t['inner'+str(i)]==l
                a,b=t[~mask],t[mask]
                assert not set(a.related)&set(b.related) and a.y.nunique()==7
                obj=fit(name,c,mat(a,n),a.y.values,a.related.values,(mat(b,n),b.y.values) if name=='LGBM' else None)
                p=predict(bundle({name:obj},name),mat(b,n))
                acc,f=score(b.y,p)
                iters.append(obj[1].best_iteration_ if name=='LGBM' else 0)
                values.append(f)
                history.append(dict(outer=i,features=n,model=name,config=j,params=json.dumps(c),inner=l,accuracy=acc,f1=f,rounds=iters[-1]))
            ranks.append((np.mean(values),-np.std(values),-j,int(np.median(iters))))
        _,_,j,r=max(ranks)
        chosen[name]=grid[-j].copy()
        if name=='LGBM':chosen[name]['n_estimators']=max(1,r)
    return chosen
