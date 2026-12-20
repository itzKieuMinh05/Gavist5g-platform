"""Isolated CPU benchmark. Measures the locked model only, with no score-based decisions."""
from common import *
from signals import inputs,features,compute,matrix
from learners import joblib,estimator,y_of
from heldout import LOCK,saved_prediction
from threadpoolctl import threadpool_limits,threadpool_info
from time import perf_counter_ns,process_time_ns
import gc

BENCH=ROOT/"benchmarks"
PROC=psutil.Process()
def rss():
    return PROC.memory_info().rss
def library_threads():
    return [{k:item.get(k) for k in ["prefix","internal_api","version","num_threads"]} for item in threadpool_info()]
def model_inputs(r):
    d=inputs(r["width_s"],"test")
    index,x,rt,_=matrix(pd.read_parquet(DATA/"seconds_test.parquet"),r["width_s"])
    z=saved_prediction(r["id"])
    for v in [index,z]:
        assert np.array_equal(d.ts,v.ts) and np.array_equal(d.session_id,v.session_id)
    raw=compute(x,rt,r["bundle"])
    assert np.allclose(raw,d[r["features"]].to_numpy(),equal_nan=True,rtol=1e-12,atol=1e-12)
    return x,rt,raw,z.prediction.to_numpy()

def stage_call(stage,bundle,m,args):
    x,rt,raw,_=args
    if stage=="extract":
        return compute(x,rt,bundle)
    if stage=="predict":
        return m.predict(raw)
    assert stage=="combined"
    return m.predict(compute(x,rt,bundle))
def time_block(stage,m,bundle,items,part):
    times=[];comparisons=0;differences=0
    ready=rss()
    begin=perf_counter_ns()
    cpu0=process_time_ns()
    cpu_intervals=0
    for args in items:
        t0=process_time_ns()
        t=perf_counter_ns()
        out=stage_call(stage,bundle,m,args)
        elapsed=perf_counter_ns()-t
        cpu_intervals+=process_time_ns()-t0
        times.append(elapsed)
        if stage=="extract":
            assert np.allclose(out,args[2],equal_nan=True,rtol=1e-12,atol=1e-12)
        else:
            comparisons+=len(out)
            differences+=int(np.sum(out!=args[3]))
        del out
    cpu1=process_time_ns()
    end=perf_counter_ns()
    return dict(stage=stage,part=part,batch=len(items[0][-1]),repeats=len(items),elapsed_ns=times,
            started_ns=begin,ended_ns=end,process_cpu_ns=cpu1-cpu0,cpu_intervals_ns=cpu_intervals,
            rss_start=ready,rss_end=rss(),checked_predictions=comparisons,disagreements=differences)
def time_fit(r,repeats):
    d=inputs(r["width_s"])
    x=d[r["features"]].to_numpy(dtype=float)
    y=y_of(d,r["task"])
    assert len(y)==r["fitted_n"]
    assert d.group.nunique()==r["groups"]
    fits=[]
    for rep in range(repeats+1):
        gc.collect()
        before=rss()
        c=process_time_ns()
        t=perf_counter_ns()
        fitted=estimator(r["config"]).fit(x,y)
        stop=perf_counter_ns()
        cpu=process_time_ns()-c
        after=rss()
        fits.append(dict(warmup=rep==0,repeat=rep,elapsed_ns=stop-t,started_ns=t,ended_ns=stop,cpu_ns=cpu,
                         rss_start=before,rss_end=after,development_windows=len(y)))
        del fitted
    return fits
def run(mid):
    plan=read(BENCH/"design.json")
    assert plan["lock_sha256"]==sha(LOCK)
    assert sha(Path(__file__))==plan["worker_sha256"]
    hardware=plan["logical_cpu"]
    if hardware is not None:
        PROC.cpu_affinity([hardware])
        assert PROC.cpu_affinity()==[hardware]
    lock=read(LOCK)
    r=lock["models"][mid]
    assert sha(ROOT/r["artifact"])==r["sha256"]
    assert r["features"]==features(r["bundle"])
    path=BENCH/"timings"/(mid+".json")
    assert not path.exists()
    info=library_threads()
    assert all(v["num_threads"]==1 for v in info),info
    start=now()
    x,rt,raw,expected=model_inputs(r)
    schedule=plan["workloads"][str(r["width_s"])]
    file=ROOT/schedule["relative_path"]
    assert sha(file)==schedule["sha256"]
    blocks=[]
    assert len(x)==schedule["windows"]
    mem0=rss()
    t=perf_counter_ns()
    model=joblib.load(ROOT/r["artifact"])
    load_ns=perf_counter_ns()-t
    mem1=rss()
    assert model.cfg==r["config"]
    checkpoints=[]
    with np.load(file,allow_pickle=False) as src:
        for batch_str,reps in plan["samples"].items():
            batch=int(batch_str)
            order=src["idx_"+batch_str]
            warm=plan["warmup"]
            assert order.shape==(reps+warm,batch)
            items=[(x[ix],rt[ix],raw[ix],expected[ix]) for ix in order]
            for stage in plan["stages"]:
                for args in items[:warm]:
                    stage_call(stage,r["bundle"],model,args)
            gc.collect()
            steps=plan["parts"]
            assert reps%steps==0
            for part in range(steps):
                cases=items[warm+part*reps//steps:warm+(part+1)*reps//steps]
                for stage in np.roll(plan["stages"],-part):
                    blocks.append(time_block(str(stage),model,r["bundle"],cases,part))
            checkpoints.append(dict(batch=batch,unique_windows=len(np.unique(order[warm:])),
                    workload_rows=int(order[warm:].size),warmups=warm))
            del items,cases
    memory_inference=PROC.memory_info()
    del model,x,rt,raw,expected
    gc.collect()
    fits=time_fit(r,plan["fit_repeats"])
    memory_all=PROC.memory_info()
    save(path,dict(id=mid,started_utc=start,ended_utc=now(),design_sha256=sha(BENCH/"design.json"),
       model_sha256=r["sha256"],workload_sha256=schedule["sha256"],windows=schedule["windows"],cpu_affinity=hardware,
       libraries=info,load_ns=load_ns,rss_before_load=mem0,rss_after_load=mem1,
       peak_wset_to_inference=getattr(memory_inference,"peak_wset",None),
       peak_wset_total=getattr(memory_all,"peak_wset",None),
       inference=blocks,training=fits,workload_checks=checkpoints))
if __name__=="__main__":
    with threadpool_limits(1):
        run(sys.argv[1])
