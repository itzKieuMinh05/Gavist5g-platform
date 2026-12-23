from models import *
import gc,platform
proc=psutil.Process()
z=load()
t,v=partition(z,5)
rows=[]
def timed(fn,count):
    fn()
    elapsed=[]
    for _ in range(count):
        start=clock()
        fn()
        elapsed.append((clock()-start)*1000)
    return np.percentile(elapsed,[50,95])
def peak():
    return proc.memory_info().peak_wset/2**20
def measure(name,n,path,call,fit):
    def restore():
        return pickle.loads(path.read_bytes())
    l50,l95=timed(restore,10)
    model=restore()
    for size in [1,128,512,1024,2000]:
        fn=call(model,size)
        p50,p95=timed(fn,100 if size==1 else 20)
        rows.append(dict(model=name,features=n,batch=size,fit_s=fit,load_p50_ms=l50,load_p95_ms=l95,batch_p50_ms=p50,batch_p95_ms=p95,throughput=1000*size/p50,artifact_bytes=path.stat().st_size,process_peak_MiB=peak()))
    save(rows,'computational_benchmark')
raw=pd.read_csv(data)
times=[]
for w in [10,30,60]:
    a,b=timed(lambda:build_window_dataset(raw,w),5)
    count=len(load(w))
    times.append(dict(width=w,seconds_rows=len(raw),windows=count,p50_ms=a,p95_ms=b,amortized_ms=a/count))
save(times,'feature_timing')
for r in read('test_results').itertuples():
    print(r.features,r.model,flush=True)
    x=mat(v,r.features)
    def make(model,size):
        pos=iter(np.random.default_rng(S).integers(0,len(x)-size+1,110))
        def run():
            j=next(pos)
            predict(model,x[j:j+size])
        return run
    measure(r.model,r.features,Path(f'{r.model}_{r.features}.pkl'),make,r.fit_s)
    gc.collect()
Path('hardware.json').write_text(json.dumps(dict(cpu=platform.processor(),os=platform.platform(),python=platform.python_version(),ram_GiB=psutil.virtual_memory().total/2**30,peak_MiB=peak()),indent=2))
