# COLD path

`raw_stream.py` consumes Kafka with its own Spark checkpoint and appends every Kafka payload to RustFS Parquet. It retains the original JSON and Kafka topic/partition/offset/timestamp, classifies records as `valid` or `quarantine`, and partitions the raw zone by status and `event_date`. Invalid JSON or event timestamps are retained; the Kafka timestamp (or `_unknown`) supplies a fallback partition.

`batch_to_warehouse.py` recursively discovers raw Parquet files and skips files with a committed marker under `processed/lambda-v1/traffic/_manifests/`. It parses and validates the original payload, preserves invalid events under `processed/lambda-v1/traffic/quarantine/`, and writes valid processed detail Parquet under a deterministic `batch_id` path.

Valid events are upserted into the Doris internal table `traffic_event_fact`, whose Unique Key is `event_id`. The batch then reads the complete fact table from Doris and recalculates `traffic_hourly`, `traffic_daily`, and `service_summary`; these tables are not computed by adding each incremental batch's aggregates. A manifest marker is written for each raw object only after all Parquet and Doris writes succeed. If a batch fails before that point, its raw files remain eligible for retry; fact upserts are idempotent and a retry recalculates aggregates from the fact table.

The fact and aggregate writes are not one Doris transaction. A failure during aggregate refresh can temporarily leave the aggregate tables at different refresh points; rerun the batch after resolving the cause. Run only one `cold-batch` at a time. The pipeline assumes immutable event content for a given `event_id`: corrections that move an event to a different date or dimension can leave an obsolete aggregate key and require a controlled rebuild. It does not automatically delete historical rows.

When upgrading an existing Doris volume from the older aggregate-only batch, reconcile old aggregate rows with the newly populated fact table before treating results as canonical. The job updates aggregate keys represented in the fact table but does not remove legacy keys absent from the fact table; any cleanup/rebuild must be a separate, reviewed migration.

Run the batch after the raw stream has caught up with Kafka:

```powershell
docker compose --profile jobs run --use-aliases --rm cold-batch
```

For large backlogs or memory-constrained environments, pass `--max-files-per-batch 10` after the service name. The job processes bounded groups, refreshes aggregates once after all fact writes succeed, and commits manifests only after that refresh.

For a fast local backlog load with a 4 GiB container limit (3 GiB Java heap, four CPU threads), use:

```powershell
docker compose -f docker-compose.yml -f compose.cold-load-4gb.override.yml --profile jobs run -d --no-deps --name gavist5g-cold-load cold-batch
docker logs -f gavist5g-cold-load
```

Start this only when Doris and RustFS are healthy and no other cold batch is running. This override enables `DORIS_WRITE_MODE=stream_load` with a direct BE endpoint and 25,000 JSON rows per request. The default sink remains JDBC. Stream Load requires strict validation, zero filtered/unselected rows, an exact loaded-row count, and successful publication before aggregate refresh and manifest commits. A failed request or publish timeout leaves manifests uncommitted for an idempotent rerun. The processed Parquet, quarantine, Unique Key upserts, and complete-fact aggregate refresh remain the same.

PostgreSQL is not used by this COLD pipeline.
