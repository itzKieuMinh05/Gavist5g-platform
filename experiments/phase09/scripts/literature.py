from study import *
from scipy.special import softmax
# Small supervised sequence models. All data-dependent scaling uses training rows.
def sequence(train,x,attention=False):
    valid=np.isfinite(x);z=np.log1p(x);mu=np.nanmean(z[train]);sd=np.nanstd(z[train]);z=np.stack([np.where(valid,(z-mu)/sd,0),valid],axis=-1).astype("f")
    return z
class Network:
    def __init__(self,attention):
        self.att=attention;self.rng=np.random.default_rng(42);self.weights=[];self.steps=0
        shapes=([(2,8),(8,8),(8,8),(8,8)] if attention else [(6,8),(24,8),(24,8)])+[(8,7)]
        for a,b in shapes:self.weights.append(self.rng.normal(0,np.sqrt(1/a),(a,b)).astype("f"))
        self.m=[np.zeros_like(w) for w in self.weights];self.v=[np.zeros_like(w) for w in self.weights]
    def run(self,x,target=None):
        w=self.weights;cache=[]
        if self.att:
            h=x@w[0];q=h@w[1];k=h@w[2];v=h@w[3];a=softmax(q@k.transpose(0,2,1)/np.sqrt(8),axis=-1).astype("f");u=a@v+h;h2=np.maximum(u,0)
        else:
            h2=x
            for weight in w[:-1]:
                pad=np.pad(h2,((0,0),(1,1),(0,0)));stack=np.concatenate([pad[:,s:s+x.shape[1]] for s in range(3)],axis=2);y=stack@weight;cache.append((stack,y));h2=np.maximum(y,0)
        pool=h2.mean(1);p=softmax(pool@w[-1],axis=-1)
        if target is None:return p.argmax(1)
        dz=p.copy();dz[np.arange(len(p)),target]-=1;dz/=len(p);grads=[None]*len(w);grads[-1]=pool.T@dz;dh=np.broadcast_to((dz@w[-1].T)[:,None,:]/x.shape[1],h2.shape)
        def mm(a,b):return a.reshape(-1,a.shape[-1]).T@b.reshape(-1,b.shape[-1])
        if self.att:
            du=dh*(u>0);da=du@v.transpose(0,2,1);dv=a.transpose(0,2,1)@du;ds=a*(da-(da*a).sum(-1,keepdims=True))/np.sqrt(8);dq=ds@k;dk=ds.transpose(0,2,1)@q
            grads[1:4]=[mm(h,g) for g in [dq,dk,dv]];grads[0]=mm(x,du+dq@w[1].T+dk@w[2].T+dv@w[3].T)
        else:
            for i in reversed(range(3)):
                st,h=cache[i];du=dh*(h>0);grads[i]=mm(st,du);dc=du@w[i].T;chunks=np.split(dc,3,axis=2);dh=chunks[1].copy();dh[:,:-1]+=chunks[0][:,1:];dh[:,1:]+=chunks[2][:,:-1]
        self.steps+=1
        for i,g in enumerate(grads):
            self.m[i]=.9*self.m[i]+.1*g;self.v[i]=.999*self.v[i]+.001*g*g
            w[i]-=.004*(self.m[i]/(1-.9**self.steps))/(np.sqrt(self.v[i]/(1-.999**self.steps))+1e-8)
def main():
    sec=pd.read_parquet(DATA/"seconds_development.parquet");m=manifest().set_index("session_id");rows=[];arr=[]
    for sid,g in sec.groupby("session_id",sort=True):
        t,x,_,_=align(g,60);use=np.isfinite(x).any(1);arr.extend(x[use]);rows.extend([sid]*use.sum())
    x=np.array(arr);d=m.loc[rows].reset_index();ids=d.application.map(dict(zip(APPS,range(7)))).to_numpy();logs=[]
    for att in [False,True]:
        for fold in range(4):
            tr=np.where(d.cv_fold.astype(int)!=fold)[0];va=np.where(d.cv_fold.astype(int)==fold)[0]
            z=sequence(tr,x);net=Network(att);st=perf_counter()
            for epoch in range(8):
                order=net.rng.permutation(tr)
                for b in np.array_split(order,int(np.ceil(len(tr)/64))):net.run(z[b],ids[b])
            train=perf_counter()-st;st=perf_counter();p=np.concatenate([net.run(z[b]) for b in np.array_split(va,int(np.ceil(len(va)/64)))])
            logs.append(dict(paper="MEGATRON" if att else "Bitstream Shape",classification="adaptation",task="seven apps",fold=fold,windows=len(va),macro_f1=score(ids[va],p),accuracy=(ids[va]==p).mean(),train_s=train,inference_us_window=(perf_counter()-st)*1e6/len(va)))
            print("J",att,fold,flush=True)
    out("sota_reproduction_results",logs)
if __name__=="__main__":main()
