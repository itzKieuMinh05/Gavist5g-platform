from common import *
from itertools import combinations
from collections import Counter
from sklearn.model_selection import StratifiedGroupKFold
import sys
sys.path.append('..')
import prepare_colab_dataset as prep
d=pd.read_csv(data)
m=read('../results/split_manifest').set_index('session_id')
assert set(m.index)==set(d.session_id+'.csv') and len(m)==122
stats={}; events={}; seq={}
for s,r in m.iterrows():
    p=prep.DATA_DIR/s
    assert sha(p)==r.file_sha256,s
    raw=pd.read_csv(p,usecols=['Time','Source','Destination','Protocol','Length'])
    events[s]=Counter(pd.util.hash_pandas_object(raw,index=False).tolist())
    a=prep.process_file(p)
    b=d[d.session_id==s[:-4]].reset_index(drop=True)
    pd.testing.assert_frame_equal(a,b,check_dtype=False,rtol=1e-7,atol=1e-7)
    stats[s]=len(raw)
    seq[s]=b.set_index('second_ts').total_bytes
print('raw checked',sum(stats.values()))
edges=read('../results/group_edges')
parent={s:s for s in m.index}
def root(s):
    while s!=parent[s]:s=parent[s]
    return s
def join(a,b):
    parent[root(a)]=root(b)
for a,b in edges.iloc[:,:2].values:join(a,b)
pairs=[]; conflict=set()
for a,b in combinations(m.index,2):
    x,y=seq[a],seq[b]
    n=0; corr=np.nan; matched=0
    if max(x.index.min(),y.index.min())<=min(x.index.max(),y.index.max()):
        n=sum((events[a]&events[b]).values())
        matched=len(x.index.intersection(y.index))
        if matched>=60:corr=x.corr(y)
    frac=n/min(stats[a],stats[b])
    exact=n==stats[a]==stats[b]
    near=frac>=.8 or (matched>=60 and corr>=.995)
    clash=near and m.loc[a,'application']!=m.loc[b,'application']
    if near:join(a,b)
    if clash:conflict.update([a,b])
    pairs.append(dict(a=a,b=b,matched=n,containment=frac,common_seconds=matched,byte_corr=corr,exact=exact,near=near,conflict=clash))
save(pairs,'duplicate_audit')
m['related']=pd.factorize([root(s) for s in m.index])[0]
m['conflict']=m.index.isin(conflict)
m['partition']=np.where(m.related.isin(m.loc[m.split=='test','related']),'test','development')
m['events']=pd.Series(stats)
m.index=m.index.str[:-4]
m=m.reset_index()
save(m,'session_groups')
print(m.groupby('partition').agg({'events':'sum','related':'nunique','session_id':'size'}),len(conflict))
coverage=[];legacy=[];folds=[]
for w in [30,10,60]:
    z=build_window_dataset(d,w)
    _,idx=stratified_session_split(z)
    test=set(z.iloc[idx].session_id)
    old=m.session_id.isin(test)
    shared=set(m[old].related)&set(m[~old].related)
    legacy.append(dict(width=w,test=len(idx),groups_shared=len(shared),conflict_groups_shared=m[m.related.isin(shared)&m.conflict].related.nunique(),duplicate19=z.duplicated(F).sum(),duplicate15=z.duplicated([c for c in F if not c.startswith('artt')]).sum()))
    g=d.assign(bin=d.second_ts//w).groupby('session_id').bin
    c=m.copy()
    c['candidate']=c.session_id.map(g.max()-g.min()+1)
    c['empty']=c.candidate-c.session_id.map(g.nunique())
    c['valid']=c.session_id.map(z.session_id.value_counts()).fillna(0).astype(int)
    c['excluded']=c.candidate-c.valid-c['empty']
    c['width']=w
    coverage.append(c)
    z.merge(m[['session_id','partition','related','conflict']],validate='many_to_one').to_pickle(str(w)+'.pkl')
save(pd.concat(coverage),'coverage_by_session')
save(legacy,'legacy_audit')
print(legacy)
dev=m[m.partition=='development']
print(dev.groupby('application').related.nunique())
def split(t,k):
    # Stratify sessions, not windows. Select a complete partition by label counts only.
    best=None
    for seed in range(S,S+128):
        cv=StratifiedGroupKFold(k,shuffle=True,random_state=seed)
        v=np.empty(len(t),int)
        for j,(a,b) in enumerate(cv.split(t,t.application,t.related)):v[b]=j
        counts=pd.crosstab(v,t.application.to_numpy())
        loss=((counts/counts.sum()-1/k)**2).to_numpy().sum()
        if counts.min().min()>0 and (best is None or loss<best[0]):best=(loss,v,seed)
    assert best is not None
    return best[1],best[2]
outer,seed=split(dev,5)
m['outer']=-1;m.loc[dev.index,'outer']=outer
m['outer_seed']=seed
for j in range(6):
    t=m[(m.partition=='development')&(m.outer!=j)]
    inner,s=split(t,3)
    m['inner'+str(j)]=-1
    m.loc[t.index,'inner'+str(j)]=inner
    m['seed'+str(j)]=s
for col in ['partition','outer']+['inner'+str(i) for i in range(6)]:
    assert m.groupby('related')[col].nunique().max()==1
save(m,'split_manifest')
Path('lock.json').write_text(json.dumps({str(f):sha(f) for f in [data,'split_manifest.csv',P/'build_colab_notebook.py','duplicate_audit.csv']},indent=2))
print('LOCKED',seed)
