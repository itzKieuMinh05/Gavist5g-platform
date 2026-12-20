"""Single worker at a time. Fixed replay workload and checkpoints for each locked ID."""
from common import *
from heldout import LOCK,PASSFILE,sealed_pass
from time import perf_counter_ns,get_clock_info
import random

BENCH=ROOT/"benchmarks";DESIGN=BENCH/"design.json"
WORKER=ROOT/"scripts"/"bench_worker.py"
SAMPLES={"1":420,"128":180}
WARMUP=12

def design(lock):
    path=BENCH/"workloads"
    for p in [path,BENCH/"timings",BENCH/"memory",ROOT/".cache"/"bench_logs"]:
        p.mkdir(exist_ok=True,parents=True)
    if DESIGN.exists():
        doc=read(DESIGN)
        assert doc["worker_sha256"]==sha(WORKER) and doc["lock_sha256"]==sha(LOCK)
        assert doc["samples"]==SAMPLES and doc["test_pass_sha256"]==sha(PASSFILE)
        return doc
    features=pd.read_csv(RESULTS/"feature_build.csv")
    workloads={}
    for w in sorted({r["width_s"] for r in lock["models"].values()}):
        rec=features[(features.split=="test")&(features.window_s==w)].iloc[0]
        n=int(rec.n)
        generated={}
        for bs,times in SAMPLES.items():
            b=int(bs)
            rng=np.random.default_rng(SEED+1000*w+b)
            count=(times+WARMUP)*b
            order=np.concatenate([rng.permutation(n) for j in range((count+n-1)//n)])[:count].reshape(-1,b)
            generated["idx_"+bs]=order
        f=path/f"{w}s.npz"
        if not f.exists():np.savez_compressed(f,**generated)
        with np.load(f,allow_pickle=False) as src:
            for k,v in generated.items():assert np.array_equal(src[k],v)
        workloads[str(w)]=dict(relative_path=f.relative_to(ROOT).as_posix(),sha256=sha(f),
            windows=n,feature_sha256=rec.sha256)
    affinity=psutil.Process().cpu_affinity() if hasattr(psutil.Process(),"cpu_affinity") else []
    cpu=affinity[len(affinity)//2] if affinity else None
    order=sorted(lock["models"])
    random.Random(SEED).shuffle(order)
    plan=dict(started_utc=now(),order=order,seed=SEED,thread_limit=1,logical_cpu=cpu,environment=environment(),
        lock_sha256=sha(LOCK),test_pass_sha256=sha(PASSFILE),worker_sha256=sha(WORKER),
        workload="Permutations of the sealed test windows within each width. Warm-ups removed before timing.",
        stages=["extract","predict","combined"],warmup=WARMUP,parts=6,samples=SAMPLES,fit_repeats=5,
        training_warmups=1,observer_target_ms=10,workloads=workloads,
        timer=get_clock_info("perf_counter").__dict__,cpu_timer=get_clock_info("process_time").__dict__)
    save(DESIGN,plan)
    return plan

def measure(mid,plan):
    timing=BENCH/"timings"/(mid+".json")
    memory=BENCH/"memory"/(mid+".json")
    if timing.exists() and memory.exists():
        assert sha(timing)==read(memory)["timing_sha256"] and read(timing)["design_sha256"]==sha(DESIGN)
        return read(timing)
    assert not timing.exists() and not memory.exists(),mid
    errors=ROOT/".cache"/"bench_logs"/(mid+"_"+str(perf_counter_ns())+".log")
    observed=[]
    t0=perf_counter_ns()
    with errors.open("x",encoding="utf-8") as fp:
        child=subprocess.Popen([sys.executable,"-B","-u",str(WORKER),mid],cwd=REPO,
            stdout=fp,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        proc=psutil.Process(child.pid)
        while child.poll() is None:
            try:
                t=perf_counter_ns()
                rss=proc.memory_info().rss
                observed.append((t,rss))
            except (psutil.NoSuchProcess,psutil.AccessDenied):
                pass
            try:
                child.wait(timeout=plan["observer_target_ms"]/1000)
            except subprocess.TimeoutExpired:
                pass
        rc=child.wait()
    if rc!=0:
        print(errors.read_text(encoding="utf-8",errors="replace")[-4000:])
        raise RuntimeError(f"Worker {mid} failed with status {rc}")
    raw=read(timing)
    assert len(observed)>0 and raw["id"]==mid
    assert len(raw["inference"])==len(SAMPLES)*plan["parts"]*len(plan["stages"])
    assert len(raw["training"])==plan["fit_repeats"]+1
    save(memory,dict(id=mid,timing_sha256=sha(timing),elapsed_ns=perf_counter_ns()-t0,
            monitor="timestamp perf_counter_ns, child working set bytes",observations=observed))
    return raw
def main():
    guard(6)
    lock=sealed_pass();plan=design(lock)
    assert set(plan["order"])==set(lock["models"])
    t0=perf_counter()
    print("Design",sha(DESIGN),"logical CPU",plan["logical_cpu"],"repeats",SAMPLES,flush=True)
    for i,mid in enumerate(plan["order"],1):
        t=perf_counter()
        raw=measure(mid,plan)
        differences=sum(rec["disagreements"] for rec in raw["inference"])
        assert raw["model_sha256"]==lock["models"][mid]["sha256"]
        print(f"{i}/{len(plan['order'])} {mid}  worker={perf_counter()-t:.1f}s  total={perf_counter()-t0:.1f}s  peak={raw['peak_wset_total']/2**20:.1f} MiB  mismatches={differences}",flush=True)
    complete=BENCH/"completed.json"
    if not complete.exists():save(complete,dict(finished_utc=now(),models=len(plan["order"]),design_sha256=sha(DESIGN)))
if __name__=="__main__":main()
