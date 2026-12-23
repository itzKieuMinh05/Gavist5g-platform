from models import *
import torch,io
from torch import nn
torch.set_num_threads(2)
torch.use_deterministic_algorithms(True)
exec(source[source.index('class CNN1DNet'):source.index('def train_eval_dl')])
z=load()
_,v=partition(z,5)
w,x=build_window_dataset(pd.read_csv(data),30,True)
assert w[['session_id','window_id']].equals(z[['session_id','window_id']])
u=x[v.index]
rows=[]
def timeit(fn,k):
    fn()
    times=[]
    for _ in range(k):
        start=clock()
        fn()
        times.append(1000*(clock()-start))
    return np.percentile(times,[50,95])
with torch.no_grad():
    for r in read('deep_test').itertuples():
        name=r.model
        path=Path(name+'.pt')
        def restore():
            net={'CNN':lambda:CNN1DNet(7,7),'BiLSTM-Attention':lambda:BiLSTMNet(7,7),'Transformer':lambda:TemporalTransformerNet(7,30,7)}[name]()
            state,mean,sd=torch.load(path,weights_only=False,map_location='cpu')
            net.load_state_dict(state)
            return net.eval(),mean,sd
        l50,l95=timeit(restore,10)
        net,mean,sd=restore()
        def run(xx):
            return torch.cat([net(q).argmax(1) for q in torch.from_numpy((xx-mean)/sd).split(256)]).numpy()
        assert np.array_equal(run(u),read(f'deep_{name}_5').p)
        for size in [1,128,512,1024,2000]:
            it=iter(np.random.default_rng(S).integers(0,len(u)-size+1,110))
            def call():
                pos=next(it)
                run(u[pos:pos+size])
            a,b=timeit(call,100 if size==1 else 20)
            rows.append(dict(model=name,batch=size,fit_s=r.fit_s,load_p50_ms=l50,load_p95_ms=l95,batch_p50_ms=a,batch_p95_ms=b,throughput=1000*size/a,artifact_bytes=path.stat().st_size,process_peak_MiB=psutil.Process().memory_info().peak_wset/2**20))
            save(rows,'deep_benchmark')
        print(name,flush=True)
