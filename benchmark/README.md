# Repeatable benchmark runbook

This runbook measures full-dataset Kafka ingestion and COLD batch ETL on the local Lambda stack. It does not impose hardware-specific pass/fail thresholds. Record the machine, Docker memory allocation, dataset row count, and environment settings with every result.

## Preparation

1. Use an isolated Compose project and a known RustFS/Doris state. Do not run the producer or another batch job concurrently; only one COLD batch may run at a time.
2. Allocate about 14 GB to Docker on a 16 GB machine.
3. Start services and confirm Kafka, both Spark jobs, PostgreSQL, RustFS, and Doris are healthy:

```powershell
docker compose up -d --build
docker compose ps
```

4. Confirm the dataset path and Kafka topic in `docker-compose.yml`. The official dataset currently contains 122 CSV files and about 913,987 rows; validate against the actual files before comparing results.

## Measure producer/Kafka ingestion

Run this in PowerShell from the project root:

```powershell
$timer = [System.Diagnostics.Stopwatch]::StartNew()
docker compose --profile tools run --rm data-producer
if ($LASTEXITCODE -ne 0) { throw "Producer failed with exit code $LASTEXITCODE" }
$timer.Stop()
"Producer elapsed seconds: {0:N2}" -f $timer.Elapsed.TotalSeconds
```

This measures CSV scan, normalization, and Kafka publication. The default `REPLAY_SPEED=0` maximizes producer throughput while retaining original event timestamps.

## Wait for the cold consumer

The raw Spark stream must finish consuming the replay before timing the batch. Inspect the Spark application and Kafka consumer progress in the Spark UI (`http://localhost:8088`) and wait for backlog to clear. The producer reports Kafka-acknowledged totals and per-file invalid-timestamp counts. Replaying a file produces stable event IDs; the COLD manifest skips already committed raw Parquet objects.

## Measure COLD batch

```powershell
$timer = [System.Diagnostics.Stopwatch]::StartNew()
docker compose --profile jobs run --use-aliases --rm cold-batch
if ($LASTEXITCODE -ne 0) { throw "Cold batch failed with exit code $LASTEXITCODE" }
$timer.Stop()
"Cold batch elapsed seconds: {0:N2}" -f $timer.Elapsed.TotalSeconds
```

The measured time includes RustFS object listing and reads for uncommitted raw files, normalization, deduplication, processed/quarantine Parquet writes, incremental fact upserts, a full Doris fact-table read for aggregate refresh, and Doris JDBC writes. Report the count and size of newly processed raw objects separately from the total fact-table size: only raw files are incrementally selected, while aggregate refresh currently scans the full fact table.

## Reconcile outputs and resource use

For an isolated benchmark dataset, the Doris hourly aggregate count should equal the number of valid unique source events:

```powershell
docker compose --profile tools run --rm doris-client --host=doris-fe --port=9030 --user=gavist5g --database=gavist5g_warehouse --execute "SELECT SUM(event_count) FROM traffic_hourly"
docker compose exec postgres psql -U gavist5g -d gavist5g_warehouse -c "SELECT SUM(event_count) FROM hot.traffic_minute_agg"
docker compose stats --no-stream
```

Replace connection values with those in `docker-compose.yml` and `.env.credentials`. COLD totals include all valid facts already in Doris, while HOT totals represent retained aggregate windows. Compare counts only after documenting that state. `docker compose stats --no-stream` provides a point-in-time memory/CPU snapshot; collect it during producer and batch runs for peak resource estimates.

## Result template

| Run | Host/CPU/RAM | Docker memory | CSV files / valid unique rows | Kafka partitions | Producer seconds | COLD batch seconds | HOT count | Doris count | Peak memory |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | | | | | | | | | |

For repeated comparisons, use a newly provisioned isolated Compose project and a new dataset prefix; do not delete the normal development volumes or mutate warehouse data as part of this runbook.
