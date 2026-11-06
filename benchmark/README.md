# Repeatable benchmark runbook

This runbook measures full-dataset Kafka ingestion and COLD batch ETL on the local Lambda stack. It does not impose hardware-specific pass/fail thresholds. Record the machine, Docker memory allocation, dataset row count, and environment settings with every result.

## Preparation

1. Use a fresh dataset replay state; do not run the producer or another batch job concurrently.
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

The raw Spark stream must finish consuming the replay before timing the batch. Inspect the Spark application and Kafka consumer progress in the Spark UI (`http://localhost:8088`) and wait for backlog to clear. If the batch count is short, wait longer and rerun batch; deterministic event IDs and Doris Unique Keys make repeat processing logically idempotent.

## Measure COLD batch

```powershell
$timer = [System.Diagnostics.Stopwatch]::StartNew()
docker compose --profile jobs run --use-aliases --rm cold-batch
if ($LASTEXITCODE -ne 0) { throw "Cold batch failed with exit code $LASTEXITCODE" }
$timer.Stop()
"Cold batch elapsed seconds: {0:N2}" -f $timer.Elapsed.TotalSeconds
```

The measured time includes RustFS raw reads, normalization, deduplication, Parquet output, aggregation, and Doris JDBC writes. It rescans the full raw prefix, so report raw object size and whether it contains earlier replays.

## Reconcile outputs and resource use

For a clean benchmark dataset, the Doris hourly aggregate count should equal the number of valid unique source events:

```powershell
docker compose --profile tools run --rm doris-client --host=doris-fe --port=9030 --user=gavist5g --database=gavist5g_warehouse --execute "SELECT SUM(event_count) FROM traffic_hourly"
docker compose exec postgres psql -U gavist5g -d gavist5g_warehouse -c "SELECT SUM(event_count) FROM hot.traffic_minute_agg"
docker compose stats --no-stream
```

Replace connection values with those in `docker-compose.yml` and `.env.credentials`. COLD totals can include prior datasets/replays if the Doris volume was already populated; HOT totals represent retained aggregate windows. Compare counts only after documenting that state. `docker compose stats --no-stream` provides a point-in-time memory/CPU snapshot; collect it during producer and batch runs for peak resource estimates.

## Result template

| Run | Host/CPU/RAM | Docker memory | CSV files / valid unique rows | Kafka partitions | Producer seconds | COLD batch seconds | HOT count | Doris count | Peak memory |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | | | | | | | | | |

For repeated comparisons, start from an isolated Compose project and clean Kafka/checkpoint/object-store/Doris state. Never delete the normal development volumes to reset a benchmark.
