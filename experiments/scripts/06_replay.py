"""Supplemental offline replay from the in-memory Doris projection. No SQL/network/queue timings."""
from common import *
from heldout import sealed_pass,saved_prediction,inputs
from records import manifest,seconds
from signals import matrix,compute
from learners import joblib
from time import perf_counter_ns
from threadpoolctl import threadpool_limits
from importlib import import_module
import gc

def main():
    guard(6)
    lock=sealed_pass()
    plan=read(ROOT/"benchmarks"/"design.json")
    if plan["logical_cpu"] is not None:psutil.Process().cpu_affinity([plan["logical_cpu"]])
    describe=import_module("06_collect").describe
    man=manifest()
    d=facts(["session_id","event_time","traffic_bytes","latency_ms","seq"])
    raw=d.loc[d.session_id.isin(man.loc[man.split=="test","session_id"])].copy()
    del d
    observed=pd.read_parquet(DATA/"seconds_test.parquet").reset_index(drop=True)
    pd.testing.assert_frame_equal(seconds(raw).reset_index(drop=True),observed,check_exact=True)
    mids=list(dict.fromkeys([*lock["selections"].values(),"legacy_binary_RF_A30",
             "fixed_multiclass_Hybrid_ABCD60","multiclass_RF_ABCD30","multiclass_Hybrid_ABCD30"]))
    rows=[];checks=0
    for mid in mids:
        rec=lock["models"][mid]
        model=joblib.load(ROOT/rec["artifact"])
        z=saved_prediction(mid)
        w=rec["width_s"];bundle=rec["bundle"]
        baseline=inputs(w,"test")[rec["features"]].to_numpy()
        for rep in range(-3,40):
            t=perf_counter_ns()
            sec=seconds(raw)
            t1=perf_counter_ns()
            ix,x,rt,stats=matrix(sec,w)
            t2=perf_counter_ns()
            feats=compute(x,rt,bundle)
            t3=perf_counter_ns()
            p=model.predict(feats)
            t4=perf_counter_ns()
            assert np.array_equal(ix.session_id,z.session_id) and np.array_equal(ix.ts,z.ts)
            assert np.allclose(feats,baseline,equal_nan=True,rtol=1e-12,atol=1e-12)
            assert np.array_equal(p,z.prediction)
            if rep>=0:
                checks+=len(p)
                rows.append(dict(id=mid,width_s=w,bundle=bundle,raw_events=len(raw),sessions=raw.session_id.nunique(),
                    observed_seconds=len(sec),windows=len(p),repeat=rep,aggregation_ms=(t1-t)/1e6,align_filter_ms=(t2-t1)/1e6,
                    extract_ms=(t3-t2)/1e6,predict_ms=(t4-t3)/1e6,total_local_ms=(t4-t)/1e6))
            del sec,ix,x,rt,stats,feats,p
        del model
        gc.collect()
        print(mid,len(z),"× 40 complete",flush=True)
    replay=pd.DataFrame(rows)
    summaries=[]
    for mid,g in replay.groupby("id"):
        for stage in ["aggregation","align_filter","extract","predict","total_local"]:
            values=g[stage+"_ms"].to_numpy()
            a=g.iloc[0]
            summaries.append(dict(id=mid,width_s=a.width_s,bundle=a.bundle,raw_events=a.raw_events,
                observed_seconds=a.observed_seconds,windows=a.windows,sessions=a.sessions,
                stage=stage,warmup=3,**describe(values)))
    assert np.allclose(replay.total_local_ms,replay[["aggregation_ms","align_filter_ms","extract_ms","predict_ms"]].sum(axis=1))
    csv("offline_replay_samples.csv",replay)
    csv("offline_replay.csv",summaries)
    print("Verified",checks,"replayed predictions")
if __name__=="__main__":
    with threadpool_limits(1):main()
