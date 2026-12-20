"""Cross-check provenance only. Training, feature engineering and all labels use Doris."""
from common import *
def inventory(f):
    out=[]
    by=f.groupby("session_id",observed=True)
    filemap={p.relative_to(REPO/"data").as_posix():p for p in (REPO/"data").rglob("*.csv")}
    assert set(filemap)==set(by.groups)
    legacy=pd.read_parquet(DATA/"legacy_doris_30s.parquet")
    for sid,g in by:
        rec=g.iloc[0]; app=rec.service_type
        assert g[["service_type","service_category","dataset_scope","connection"]].nunique().max()==1
        assert rec.service_category==("Online Gaming" if app in GAMES else "Video Streaming")
        path=filemap[sid]
        src=pd.read_csv(path,usecols=["Time","Length","ARTT"],parse_dates=["Time"])
        assert len(g)==len(src)
        src_eq=(np.array_equal(g.event_time.values,src.Time.values) and
            np.array_equal(g.traffic_bytes.values,src.Length.values) and
            np.array_equal(g.latency_ms.values,src.ARTT.values,equal_nan=True))
        # One non-AS organization is a proxy for the access side, not a guaranteed device ID.
        access=g.loc[~g.org.str.startswith("AS") & g.org.ne("Unknown")]
        assert access.org.nunique()==1 and access.country.nunique()==1
        time=g.event_time
        secs=g.groupby("event_time",sort=True).traffic_bytes.sum()
        payload=np.stack([time.to_numpy().astype("datetime64[s]").astype("int64"),
                g.traffic_bytes.astype("int64"), g.latency_ms.fillna(-1).astype("int64")],axis=1)
        out.append(dict(session_id=sid,application=app,category="Gaming" if app in GAMES else "Streaming",
            scope=rec.dataset_scope,connection=rec.connection,access_country=access.country.iloc[0],
            access_operator=access.org.iloc[0],access_city=access.city.mode().iat[0],
            source_file="data/"+sid,file_sha256=sha(path),file_bytes=path.stat().st_size,
            ordered_core_sha256=hashlib.sha256(payload.astype("<i8").tobytes()).hexdigest(),
            source_rows_equal_time_length_artt=src_eq,events=len(g),traffic_bytes=int(g.traffic_bytes.sum()),
            first_time=time.min(),last_time=time.max(),duration_s=int((time.max()-time.min()).total_seconds())+1,
            observed_seconds=len(secs),missing_rtt=int(g.latency_ms.isna().sum()),
            max_rtt_ms=g.latency_ms.max(),mean_rtt_ms=g.latency_ms.mean(),
            windows_30s=int(legacy.session_id.eq(sid).sum())))
    return pd.DataFrame(out)
def app_constraints(inv):
    # Necessary conditions for recovering the archive from a union of WHOLE captures.
    # Counts are lower-bounded by source rows. Traffic was rounded to .01 MB.
    archived=read(ARCHIVE)["dataset_profile"]; rows=[]
    for a in archived["by_service"]:
        g=inv[inv.application==a["service_type"]]
        allowed=g[g.max_rtt_ms<=a["peak_rtt_ms"]]
        target=a["events"]; target_bytes=round(a["traffic_mb"]*1e6)
        opts=[(0,0,0,0)]
        for r in allowed.itertuples():
            opts += [(n+r.events,b+r.traffic_bytes,max(m,r.max_rtt_ms),k+1)
                     for n,b,m,k in opts if n+r.events<=target and b+r.traffic_bytes<=target_bytes+5000]
        match=[k for n,b,m,k in opts if n==target and abs(b-target_bytes)<=5000 and m==a["peak_rtt_ms"]]
        rows.append(dict(application=a["service_type"],current_files=len(g),current_events=g.events.sum(),
             archive_events=target,archive_peak_ms=a["peak_rtt_ms"],archive_MB=a["traffic_mb"],
             files_with_compatible_peak=len(allowed),candidate_whole_file_subsets=len(match),
             possible_subset_sizes="|".join(map(str,sorted(set(match)))) or "none"))
    return pd.DataFrame(rows)
def main():
    assert sha(SNAP)==read(DATA/"doris_snapshot.json")["sha256"]
    df=facts()
    inv=inventory(df)
    print(inv.groupby("application").agg(files=("session_id","size"),event_count=("events","sum"),windows=("windows_30s","sum")))
    print("matched",inv.source_rows_equal_time_length_artt.sum(),"of",len(inv))
    print(inv[~inv.source_rows_equal_time_length_artt].session_id.tolist()[:6])
    matches=app_constraints(inv)
    print(matches.to_string(index=False))
    assert set(inv.application)==set(APPS)
    csv("dataset_inventory.csv",inv)
    csv("archive_recovery_checks.csv",matches)
    env=environment()
    write(CFG/"requirements.lock","".join(f"{k}=={v}\n" for k,v in env["packages"].items() if k!="pip"))
    ref_files=["scripts/run_cold_ml.py","scripts/benchmark_cold_path.py","ingestion/producer.py",
        "infrastructure/doris/init/traffic_warehouse.sql","docker-compose.yml",
        "benchmark/results/cold_path_20261203_081008.json","pipelines/cold/batch_to_warehouse.py",
        "pipelines/doris_sink.py","compose.batch-fast.override.yml","compose.cold-load-4gb.override.yml"]
    # Hash protected project sources as currently checked out, including pre-existing local edits.
    tracked=subprocess.check_output(["git","ls-files","-z"],cwd=REPO).decode().split("\x00")
    protected=sorted({x for x in [*tracked,*ref_files] if x and not x.startswith(("experiments/",".env"))
                      and (REPO/x).is_file()})
    save(CFG/"protected_files.json",{x:sha(REPO/x) for x in protected})
    save(RESULTS/"reproducibility.json",dict(utc=now(),environment=env,seed=SEED,
        ref_git=subprocess.check_output(["git","rev-parse","HEAD"],cwd=REPO).decode().strip(),
        archive_python=read(ARCHIVE)["environment"]["python"],protected_files_sha256=sha(CFG/"protected_files.json"),
        data_source="Doris gavist5g_warehouse.traffic_event_fact (read-only SELECT)",snapshot_sha256=sha(SNAP),
        snapshot_metadata="../data/doris_snapshot.json",source_inventory_sha256=sha(RESULTS/"dataset_inventory.csv"),
        legacy_query=read(DATA/"legacy_extract.json"),feature_names=list(OLD),window_s=30,min_observed_s=10,
        split="shuffle sorted sessions per binary label with random.Random(42), 20% test rounded independently",
        rf=dict(n_estimators=30,max_depth=5,random_state=SEED),
        hybrid=dict(scaler="StandardScaler",min_cluster_size=100,min_samples=15,min_membership=.7,
                    min_train_purity=.99,min_val_accuracy=.99,min_val_windows=30,min_val_groups=2,
                    min_branch_windows=15,outlier_rf_confidence=1,core_dist_n_jobs=1),
        archive_sha256=sha(ARCHIVE),commands=["01_snapshot.py","01_baseline.py","01_inventory.py","01_report.py"]))
if __name__=="__main__":
    main()
