"""Decompose saved single-request timings by the actual sealed routing outcome."""
from common import *
from heldout import saved_prediction,sealed_pass

def main():
    guard(6);lock=sealed_pass()
    b=ROOT/"benchmarks";plan=read(b/"design.json")
    pairs=pd.read_csv(RESULTS/"paired_hybrid_benchmark.csv")
    alternating=pd.read_csv(RESULTS/"interleaved_samples.csv").query("batch==1 and contrast=='hybrid'")
    output=[]
    def timings(mid,stage):
        run=read(b/"timings"/(mid+".json"))
        entries=sorted([v for v in run["inference"] if v["batch"]==1 and v["stage"]==stage],key=lambda v:v["part"])
        return np.concatenate([v["elapsed_ns"] for v in entries])/1e6
    for row in pairs.itertuples():
        pred=saved_prediction(row.hybrid)
        work=plan["workloads"][str(row.width_s)]
        assert sha(ROOT/work["relative_path"])==work["sha256"]
        with np.load(ROOT/work["relative_path"],allow_pickle=False) as data:
            order=data["idx_1"][plan["warmup"]:,0]
        route=pred.routed.to_numpy()[order]
        subset=alternating[alternating.alternative==row.hybrid].sort_values("repeat")
        for stage in ["combined","predict","interleaved_combined"]:
            if stage=="interleaved_combined":
                ref=subset.reference_ms.to_numpy();hy=subset.alternative_ms.to_numpy()
            else:
                ref=timings(row.rf,stage);hy=timings(row.hybrid,stage)
            assert len(ref)==len(hy) and len(ref) in [180,420]
            used=route[:len(ref)]
            for name,mask in [("cluster",used),("fallback",~used)]:
                output.append(dict(id=row.hybrid,reference=row.rf,stage=stage,route=name,requests=len(mask),
                   subset=mask.sum(),fraction=mask.mean(),rf_p50_ms=np.median(ref[mask]) if mask.any() else None,
                   hybrid_p50_ms=np.median(hy[mask]) if mask.any() else None,
                   hybrid_p95_ms=np.percentile(hy[mask],95) if mask.any() else None,
                   median_ratio=np.median(hy[mask]/ref[mask]) if mask.any() else None))
    results=pd.DataFrame(output)
    assert len(results)==6*len(pairs)
    csv("latency_by_route.csv",results)
    print(results[results.id=="binary_Hybrid_ABCD30"].round(4).to_string(index=False))
if __name__=="__main__":main()
