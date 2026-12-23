from models import *
from scipy.spatial import cKDTree
d=pd.read_csv(data)
rows=[]
for w in [30,10,60]:
    z=load(w)
    b=d.assign(window_id=d.second_ts//w,pos=d.second_ts%w).pivot(index=['session_id','window_id'],columns='pos',values='total_bytes')
    x=b.reindex(pd.MultiIndex.from_frame(z[['session_id','window_id']])).to_numpy()
    assert np.all(np.isfinite(x).sum(1)>=MIN_OBS_MAP[w])
    a=np.where(np.isnan(x),-5,np.log1p(x))
    for i in range(-1,6):
        if i==-1:
            _,idxt=stratified_session_split(z)
            right=np.zeros(len(z),bool);right[idxt]=True
            left=~right
        else:
            t,v=partition(z,i)
            left=z.index.isin(t.index);right=z.index.isin(v.index)
        p,q=cKDTree(a[left]),cKDTree(a[right])
        exact,near=p.count_neighbors(q,[0.,np.log(1.01)],p=np.inf)
        rows.append(dict(width=w,fold=i,exact=exact,near_inclusive=near))
    save(rows,'trajectory_pairs')
print(pd.DataFrame(rows))
