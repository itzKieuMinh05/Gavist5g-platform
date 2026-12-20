"""Timing sensitivity with alternating model order and paired inputs. No selection or refits."""
from common import *
from heldout import sealed_pass
from bench_worker import model_inputs,BENCH,PROC
from signals import compute
from learners import joblib
from threadpoolctl import threadpool_limits
from time import perf_counter_ns
import gc

def main():
    guard(6);lock=sealed_pass()
    design=read(BENCH/"design.json")
    if design["logical_cpu"] is not None:PROC.cpu_affinity([design["logical_cpu"]])
    first=pd.read_csv(RESULTS/"paired_hybrid_benchmark.csv")
    pairs=[("hybrid",r.rf,r.hybrid) for r in first.itertuples()]
    for name in ["RF","XGBoost","LightGBM"]:
        pairs.append(("hierarchy",f"multiclass_{name}_ABCD30",f"hierarchical_{name}_ABCD30"))
    for name in ["XGBoost","LightGBM"]:
        pairs.append(("direct_family","fixed_multiclass_RF_ABCD60",f"fixed_multiclass_{name}_ABCD60"))
    samples=[];rows=[]
    for i,(contrast,left,right) in enumerate(pairs):
        a=lock["models"][left];b=lock["models"][right]
        assert a["features"]==b["features"] and a["width_s"]==b["width_s"]
        if contrast=="hybrid":assert a["config"]==b["config"]["rf"]
        w=a["width_s"];bundle=a["bundle"]
        x,rt,_,pa=model_inputs(a)
        xx,rr,_,pb=model_inputs(b)
        assert np.array_equal(x,xx,equal_nan=True) and np.array_equal(rt,rr,equal_nan=True)
        models=[joblib.load(ROOT/r["artifact"]) for r in [a,b]]
        with np.load(ROOT/design["workloads"][str(w)]["relative_path"],allow_pickle=False) as src:
            for size,reps in [(1,180),(128,90)]:
                idx=src[f"idx_{size}"][:reps+12]
                elapsed=np.zeros((reps,2))
                for step,k in enumerate(idx):
                    mat=x[k];rtt=rt[k]
                    for j in ([0,1] if (step+i)%2==0 else [1,0]):
                        start=perf_counter_ns()
                        pred=models[j].predict(compute(mat,rtt,bundle))
                        duration=(perf_counter_ns()-start)/1e6
                        assert np.array_equal(pred,[pa,pb][j][k])
                        if step>=12:elapsed[step-12,j]=duration
                assert (elapsed>0).all()
                ratio=elapsed[:,1]/elapsed[:,0]
                key=dict(contrast=contrast,reference=left,alternative=right,width_s=w,bundle=bundle,batch=size)
                for t,(v1,v2) in enumerate(elapsed):
                    samples.append(dict(**key,repeat=t,reference_first=(t+i)%2==0,reference_ms=v1,alternative_ms=v2,ratio=v2/v1))
                rows.append(dict(**key,repeats=reps,warmup=12,ref_p50_ms=np.median(elapsed[:,0]),alternative_p50_ms=np.median(elapsed[:,1]),
                        paired_ratio_p50=np.median(ratio),paired_ratio_p25=np.percentile(ratio,25),
                        paired_ratio_p75=np.percentile(ratio,75),paired_delta_median_ms=np.median(elapsed[:,1]-elapsed[:,0]),
                        alternative_faster_fraction=(ratio<1).mean()))
        print(left,"vs",right,"paired ratio",round(rows[-2]["paired_ratio_p50"],3),round(rows[-1]["paired_ratio_p50"],3),flush=True)
        del models
        gc.collect()
    csv("interleaved_latency.csv",rows);csv("interleaved_samples.csv",samples)
if __name__=="__main__":
    with threadpool_limits(1):main()
