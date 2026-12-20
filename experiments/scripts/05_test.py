"""One inference pass per precommitted ID. No fitting or scoring for selection here."""
from common import *
from learners import *
from heldout import *
from records import require_clean
from threadpoolctl import threadpool_limits
def main():
    lock=verified_lock()
    if PASSFILE.exists():
        sealed_pass()
        print("Frozen test predictions already exist. No new inference.")
        return
    TESTDIR.mkdir(parents=True,exist_ok=True)
    marker=TESTDIR/"started.json"
    if not marker.exists():save(marker,dict(started_utc=now(),lock_sha256=sha(LOCK)))
    start=read(marker)
    assert start["lock_sha256"]==sha(LOCK) and start["started_utc"]>=lock["locked_utc"]
    man=manifest()
    dev=man[man.split=="development"];test=man[man.split=="test"]
    require_clean(dev,test)
    loaded={};record={}
    for mid,r in lock["models"].items():
        w=r["width_s"]
        if w not in loaded:
            frame=inputs(w,"test")
            require_clean(dev,frame)
            assert set(test.session_id)==set(frame.session_id) and frame.group.nunique()==20 and len(test)==26
            loaded[w]=frame
        d=loaded[w]
        path=checkpoint(mid)
        if path.exists():
            z=saved_prediction(mid)
            assert np.array_equal(z.session_id,d.session_id) and np.array_equal(z.ts,d.ts)
            record[mid]=sha(path)
            continue
        model=joblib.load(ROOT/r["artifact"])
        assert model.cfg==r["config"]
        x=d[r["features"]].to_numpy(dtype=float)
        z=d[["session_id","ts","group","observed_seconds","application","category"]].copy()
        z["actual"]=y_of(d,r["task"])
        if r["name"] in ("Hybrid","HDBSCAN"):
            pred,used,cluster,strength=model.routed(x)
            z["routed"]=used
            z["cluster_id"]=cluster
            z["membership"]=strength
        else:
            pred=model.predict(x)
        z["prediction"]=pred
        allowed=set(labels(r["task"]))|({"Unknown"} if r["name"]=="HDBSCAN" else set())
        assert set(pred)<=allowed and len(z)==len(d) and not z.prediction.isna().any()
        z.to_parquet(path,compression="zstd",index=False)
        record[mid]=sha(path)
        save(path.with_suffix(".json"),dict(id=mid,utc=now(),lock_sha256=sha(LOCK),artifact_sha256=r["sha256"],
                    n=len(d),sha256=record[mid]))
        print(mid,len(d),"saved",flush=True)
    assert set(record)==set(lock["models"])
    save(PASSFILE,dict(**start,finished_utc=now(),predictions=record))
    sealed_pass()
    print("Test sealed",len(record),sha(PASSFILE))
if __name__=="__main__":
    with threadpool_limits(1):main()
