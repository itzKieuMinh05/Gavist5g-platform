# Local deployment

## Requirements and configuration

Use Docker Desktop with Linux containers/WSL2, Docker Engine with Compose v2, and PowerShell on Windows. Allocate 12-14 GB to Docker on a 16 GB machine depending on enabled profiles. Under memory pressure, enable dashboards/monitoring only when needed and avoid overlapping batch jobs. Set local credentials in `.env`; do not commit that file.

```powershell
Copy-Item .env.example .env
docker compose config --quiet
```

Check `DATASET_HOST_DIR`, Kafka external host, S3 credentials, PostgreSQL/Doris credentials, admin passwords, and the static Docker subnet `172.29.0.0/24` (change it in Compose and Doris config if it conflicts with your network).

## Start core platform

For an existing deployment, preserve all volumes and apply the idempotent PostgreSQL migration before restarting the HOT writer:

```powershell
docker compose stop hot-stream
docker compose run --rm postgres-schema
```

This keeps incompatible legacy tables; it does not delete them. The updated HOT job uses a new `hot-v3` checkpoint. After the COLD raw consumer catches up with retained Kafka data, run the HOT backfill below to rebuild the complete historical HOT aggregates.

```powershell
docker compose up -d --build
docker compose ps
```

The default stack includes Kafka, Spark master/worker, both Kafka streaming consumers, PostgreSQL HOT, RustFS, and Doris FE/BE. One-shot schema/bucket initialization services are dependencies of their consumers. The producer is run separately:

```powershell
docker compose --profile tools run --rm data-producer
```

## Batch and HOT backfill

After cold raw ingestion catches up with Kafka, use backfill to reconstruct HOT windows for accelerated historical replays:

```powershell
docker compose stop hot-stream
docker compose --profile jobs run --use-aliases --rm hot-backfill
docker compose start hot-stream
```

Run cold ETL once Parquet ingestion is complete:

```powershell
docker compose --profile jobs run --use-aliases --rm cold-batch
```

## Dashboards and monitoring

```powershell
docker compose --profile analytics up -d grafana superset
docker compose --profile monitoring up -d prometheus kafka-exporter node-exporter cadvisor
docker compose --profile tools up -d kafka-ui
```

Superset registers PostgreSQL HOT and Doris COLD datasources during initialization. Its development metadata is SQLite in the persistent `superset_home` volume. Grafana is provisioned with PostgreSQL and Prometheus. Prometheus scrapes Spark, Kafka, Doris, and infrastructure metrics.

## Verification

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\test_pipeline.ps1
```

The smoke test writes isolated HOT/Doris tables and a RustFS prefix. For full-dataset counts, throughput, and resource collection, follow [benchmark/README.md](../benchmark/README.md).

## Stop and preserve data

```powershell
docker compose down
```

Normal shutdown preserves named volumes. Do not use `docker compose down -v` unless you intend to delete Kafka data, RustFS objects, PostgreSQL data, Doris data, Superset home, Grafana/Prometheus state, and Spark checkpoints.
