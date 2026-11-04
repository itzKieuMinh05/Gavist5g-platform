# COLD path

`raw_stream.py` consumes the Kafka topic with its own Spark checkpoint and appends the original payload, deterministic event ID, and Kafka topic/partition/offset/timestamp to date-partitioned Parquet in RustFS at `raw/traffic/`.

`batch_to_warehouse.py` reads the raw prefix, merges Parquet schema versions, deduplicates events that have a non-null `event_id`, and preserves unkeyed legacy rows. It normalizes the official dataset dimensions, writes processed Parquet to `processed/lambda-v1/traffic/`, then loads hourly, daily, and service aggregates into Apache Doris. Doris Unique Key merge-on-write makes repeat loads idempotent. Batch reads the entire raw prefix on each run; incremental processing is future work.

Run the batch after the raw stream has caught up with Kafka:

```powershell
docker compose --profile jobs run --use-aliases --rm cold-batch
```

The Spark executors reach the one-off driver through the Compose network alias. PostgreSQL is not used by this COLD pipeline.
