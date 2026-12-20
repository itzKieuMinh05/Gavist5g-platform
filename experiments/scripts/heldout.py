"""Read the frozen test protocol. Aggregate and benchmark scripts only read cached predictions."""
from common import *
from records import manifest
from signals import features,inputs
LOCK=CFG/"model_lock.json"
TESTDIR=ROOT/"evaluation"/"test"
PASSFILE=ROOT/"evaluation"/"test_pass.json"
def verified_lock():
    guard(5)
    lock=read(LOCK)
    assert lock["heldout_passes"]==1
    for path,checksum in lock["artifacts"].items():assert sha(ROOT/path)==checksum,path
    for mid,r in lock["models"].items():
        assert mid==r["id"] and sha(ROOT/r["artifact"])==r["sha256"]
        assert features(r["bundle"])==r["features"] and r["groups"]==76
    assert set(lock["selections"].values())<=set(lock["models"])
    return lock
def checkpoint(mid):
    return TESTDIR/(mid+".parquet")
def saved_prediction(mid):
    p=checkpoint(mid)
    rec=read(p.with_suffix(".json"))
    assert rec["id"]==mid and rec["lock_sha256"]==sha(LOCK) and sha(p)==rec["sha256"]
    return pd.read_parquet(p)
def sealed_pass():
    lock=verified_lock()
    log=read(PASSFILE)
    assert log["lock_sha256"]==sha(LOCK) and log["finished_utc"]>=log["started_utc"]>=lock["locked_utc"]
    assert set(log["predictions"])==set(lock["models"])=={p.stem for p in TESTDIR.glob("*.parquet")}
    for mid,h in log["predictions"].items():
        assert sha(checkpoint(mid))==h
    return lock
