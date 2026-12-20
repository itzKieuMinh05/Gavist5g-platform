"""Rebuild all latency and resource statistics from per-invocation samples."""
from common import *
from heldout import sealed_pass,LOCK,PASSFILE
BENCH=ROOT/"benchmarks"
MIB=2**20
def describe(values):
    a=np.asarray(values,dtype=float)
    assert np.isfinite(a).all() and (a>0).all() and len(a)>1
    q=np.percentile(a,[5,25,50,75,95,99],method="linear")
    return dict(repeats=len(a),mean_ms=a.mean(),sd_ms=a.std(ddof=1),cv=a.std(ddof=1)/a.mean(),
        p05_ms=q[0],p25_ms=q[1],p50_ms=q[2],p75_ms=q[3],p95_ms=q[4],p99_ms=q[5],min_ms=a.min(),max_ms=a.max())
def resources(parts,samples):
    # perf_counter_ns has the same origin for the parent and child on this host.
    times=samples[:,0]
    peak=0;samples_seen=0
    for a in parts:
        live=samples[(times>=a["started_ns"])&(times<=a["ended_ns"]),1]
        peak=max(peak,a["rss_start"],a["rss_end"],np.max(live,initial=0))
        samples_seen+=len(live)
    return dict(rss_peak_sampled_mib=peak/MIB,rss_samples=samples_seen,
        rss_start_mib=parts[0]["rss_start"]/MIB,rss_increase_mib=(peak-parts[0]["rss_start"])/MIB)
def collect(mid,record,plan):
    timing=BENCH/"timings"/(mid+".json")
    mem=read(BENCH/"memory"/(mid+".json"))
    assert mem["timing_sha256"]==sha(timing) and mem["id"]==mid
    raw=read(timing)
    assert raw["design_sha256"]==sha(BENCH/"design.json") and raw["model_sha256"]==record["sha256"]
    assert raw["cpu_affinity"]==plan["logical_cpu"] and all(h["num_threads"]==1 for h in raw["libraries"])
    w=record["width_s"];spec=plan["workloads"][str(w)]
    assert raw["workload_sha256"]==spec["sha256"] and spec["windows"]==raw["windows"]
    mems=np.asarray(mem["observations"],dtype=np.int64)
    period=np.diff(mems[:,0])/1e6
    assert len(mems)>10 and (period>0).all()
    assert mems[0,0]<raw["inference"][0]["started_ns"] and mems[-1,0]>raw["training"][-1]["started_ns"]
    shared=dict(id=mid,task=record["task"],model=record["name"],source=record["source"],width_s=w,
            bundle=record["bundle"],features=len(record["features"]),threads=1,logical_cpu=raw["cpu_affinity"])
    training=[p for p in raw["training"] if not p["warmup"]]
    assert len(training)==plan["fit_repeats"]
    assert all(p["development_windows"]==record["fitted_n"] for p in training)
    tf=np.array([p["elapsed_ns"]/1e6 for p in training])
    cpu=np.array([p["cpu_ns"]/1e6 for p in training])
    tr=dict(**shared,train_windows=record["fitted_n"],train_groups=record["groups"],warmup=plan["training_warmups"],
          **describe(tf),cpu_mean_ms=cpu.mean(),cpu_pct_one_core=100*cpu.sum()/tf.sum(),**resources(training,mems),
          model_bytes=record["serialized_bytes"],model_mib=record["serialized_bytes"]/MIB,
          working_set_peak_mib=raw["peak_wset_total"]/MIB,working_set_to_inference_mib=raw["peak_wset_to_inference"]/MIB,
          load_ms=raw["load_ns"]/1e6,rss_before_load_mib=raw["rss_before_load"]/MIB,
          rss_after_load_mib=raw["rss_after_load"]/MIB,monitor_interval_median_ms=np.median(period),
          monitor_interval_p95_ms=np.percentile(period,95),monitor_samples=len(mems))
    assert (ROOT/record["artifact"]).stat().st_size==tr["model_bytes"]
    runs=[];blocks=[]
    for b,n in plan["samples"].items():
        batch=int(b)
        check=next(v for v in raw["workload_checks"] if v["batch"]==batch)
        assert check["workload_rows"]==batch*n and check["warmups"]==plan["warmup"]
        if batch>1:assert check["unique_windows"]==raw["windows"]
        for stage in plan["stages"]:
            chunks=sorted([r for r in raw["inference"] if r["stage"]==stage and r["batch"]==batch],key=lambda v:v["part"])
            assert [r["part"] for r in chunks]==list(range(plan["parts"]))
            seq=np.concatenate([p["elapsed_ns"] for p in chunks])/1e6
            assert len(seq)==n
            mean_parts=[]
            for q in chunks:
                ms=np.array(q["elapsed_ns"])/1e6
                assert len(ms)==q["repeats"] and q["ended_ns"]-q["started_ns"]>=sum(q["elapsed_ns"])
                blocks.append(dict(id=mid,batch=batch,stage=stage,part=q["part"],
                   **describe(ms),cpu_block_ms=q["process_cpu_ns"]/1e6,wall_block_ms=(q["ended_ns"]-q["started_ns"])/1e6))
                mean_parts.append(ms.mean())
            wall=sum(p["ended_ns"]-p["started_ns"] for p in chunks)
            process=sum(p["process_cpu_ns"] for p in chunks)
            compared=sum(p["checked_predictions"] for p in chunks)
            mismatch=sum(p["disagreements"] for p in chunks)
            assert compared==(0 if stage=="extract" else batch*n)
            runs.append(dict(**shared,batch=batch,stage=stage,warmup=plan["warmup"],parts=plan["parts"],
                available_test_windows=raw["windows"],unique_windows=check["unique_windows"],processed_windows=n*batch,
                workload_sha256=raw["workload_sha256"],checked_predictions=compared,disagreements=mismatch,
                **describe(seq),throughput_windows_s=batch*1000/seq.mean(),mean_us_window=seq.mean()*1000/batch,
                part_mean_sd_ms=np.std(mean_parts,ddof=1),**resources(chunks,mems),
                block_cpu_ms=process/1e6,block_wall_ms=wall/1e6,block_cpu_pct_one_core=100*process/wall,
                working_set_to_inference_mib=raw["peak_wset_to_inference"]/MIB))
    return tr,runs,blocks

def comparisons(perf,train,metrics):
    rout=pd.read_csv(RESULTS/"final_test_routing.csv").set_index("id")
    out=[]
    for _,m in metrics.iterrows():
        mid=m.id
        a=train[train.id==mid].iloc[0]
        g=perf[perf.id==mid].set_index(["batch","stage"])
        one=g.loc[1,"combined"];batch=g.loc[128,"combined"]
        assert len(g)==6 and m.windows==one.available_test_windows==batch.available_test_windows
        o=dict(id=mid,task=m.task,model=m.model,source=m.source,selected_for=m.selected_for,
            width_s=m.width_s,bundle=m.bundle,features=m.n_features,windows=m.windows,sessions=m.sessions,groups=m.groups,
            accuracy=m.accuracy,accuracy_low=m.accuracy_low,accuracy_high=m.accuracy_high,
            macro_f1=m.macro_f1,macro_f1_low=m.macro_f1_low,macro_f1_high=m.macro_f1_high,
            balanced_accuracy=m.balanced_accuracy,weighted_f1=m.weighted_f1,
            window_coverage=m.window_coverage,decision_coverage=m.coverage,unknown=m.unknown,accepted_macro_f1=m.accepted_macro_f1,
            cluster_coverage=rout.loc[mid,"cluster_coverage"] if mid in rout.index else None,
            fallback_windows=rout.loc[mid,"fallback"] if mid in rout.index else None,
            single_extract_p50_ms=g.loc[1,"extract"].p50_ms,single_predict_p50_ms=g.loc[1,"predict"].p50_ms,
            single_combined_mean_ms=one.mean_ms,single_combined_sd_ms=one.sd_ms,single_combined_p50_ms=one.p50_ms,
            single_combined_p95_ms=one.p95_ms,single_combined_p99_ms=one.p99_ms,single_windows_s=one.throughput_windows_s,
            batch_size=128,batch_extract_p50_ms=g.loc[128,"extract"].p50_ms,batch_predict_p50_ms=g.loc[128,"predict"].p50_ms,
            batch_combined_mean_ms=batch.mean_ms,batch_combined_p50_ms=batch.p50_ms,
            batch_combined_p95_ms=batch.p95_ms,batch_combined_p99_ms=batch.p99_ms,
            batch_combined_us_window=batch.mean_us_window,batch_windows_s=batch.throughput_windows_s,
            batch_block_cpu_pct=batch.block_cpu_pct_one_core,single_block_cpu_pct=one.block_cpu_pct_one_core,
            inference_peak_mib=a.working_set_to_inference_mib,fit_peak_sampled_mib=a.rss_peak_sampled_mib,
            lifetime_peak_mib=a.working_set_peak_mib,fit_cpu_pct=a.cpu_pct_one_core,
            fit_mean_s=a.mean_ms/1000,fit_sd_s=a.sd_ms/1000,fit_p50_s=a.p50_ms/1000,
            model_mib=a.model_mib,model_bytes=a.model_bytes)
        out.append(o)
    df=pd.DataFrame(out)
    contrasts=[]
    for _,h in df[df.model=="Hybrid"].iterrows():
        key=(df.task==h.task)&(df.width_s==h.width_s)&(df.bundle==h.bundle)&(df.source==h.source)
        candidates=df[(df.model=="RF")&key]
        assert len(candidates)==1
        a=candidates.iloc[0]
        contrasts.append(dict(task=h.task,rf=a.id,hybrid=h.id,width_s=h.width_s,bundle=h.bundle,windows=h.windows,
                cluster_coverage=h.cluster_coverage,fallback_windows=h.fallback_windows,
                accuracy_delta=h.accuracy-a.accuracy,macro_f1_delta=h.macro_f1-a.macro_f1,
                single_p50_ratio=h.single_combined_p50_ms/a.single_combined_p50_ms,
                single_p95_ratio=h.single_combined_p95_ms/a.single_combined_p95_ms,
                batch_throughput_ratio=h.batch_windows_s/a.batch_windows_s,
                size_ratio=h.model_bytes/a.model_bytes,train_mean_ratio=h.fit_mean_s/a.fit_mean_s,
                inference_peak_delta_mib=h.inference_peak_mib-a.inference_peak_mib))
    return df,pd.DataFrame(contrasts)
def main():
    guard(6)
    lock=sealed_pass();plan=read(BENCH/"design.json")
    assert read(BENCH/"completed.json")["design_sha256"]==sha(BENCH/"design.json")
    assert plan["test_pass_sha256"]==sha(PASSFILE) and plan["lock_sha256"]==sha(LOCK)
    assert set(lock["models"])==set(plan["order"]) and len(plan["order"])==len(lock["models"])
    for s in plan["workloads"].values():assert sha(ROOT/s["relative_path"])==s["sha256"]
    fits=[];timings=[];blocks=[]
    for mid in sorted(lock["models"]):
        tr,tx,b=collect(mid,lock["models"][mid],plan)
        fits.append(tr);timings.extend(tx);blocks.extend(b)
    t=pd.DataFrame(fits);perf=pd.DataFrame(timings)
    print("verified labels",perf.checked_predictions.sum(),"mismatches",perf.disagreements.sum(),flush=True)
    assert perf.disagreements.sum()==0,perf.loc[perf.disagreements>0,["id","stage","batch","disagreements"]]
    assert perf.groupby("width_s").workload_sha256.nunique().eq(1).all()
    df,effect=comparisons(perf,t,pd.read_csv(RESULTS/"final_test_metrics.csv"))
    assert len(df)==len(plan["order"]) and len(perf)==6*len(df)
    csv("inference_benchmark.csv",perf)
    csv("training_benchmark.csv",t)
    csv("latency_blocks.csv",blocks)
    csv("paired_hybrid_benchmark.csv",effect)
    for task,g in df.groupby("task"):
        csv(task+"_model_comparison.csv",g)
    print(df[df.selected_for.notna()|df.id.isin(["legacy_binary_RF_A30","multiclass_RF_ABCD30","multiclass_Hybrid_ABCD30"])][
          ["id","single_extract_p50_ms","single_predict_p50_ms","single_combined_p50_ms","single_combined_p95_ms",
           "batch_windows_s","fit_mean_s","model_mib","lifetime_peak_mib"]].round(4).to_string(index=False))
if __name__=="__main__":main()
