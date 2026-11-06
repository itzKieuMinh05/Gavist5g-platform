# Local deployment

## Requirements and configuration

Use Docker Desktop with Linux containers/WSL2, Docker Engine with Compose v2, and PowerShell on Windows. Allocate 12-14 GB to Docker on a 16 GB machine. The default stack includes dashboards and monitoring; avoid overlapping batch jobs under memory pressure. Non-secret settings are declared in `docker-compose.yml`; keep local credentials in the ignored `.env.credentials` file.

```powershell
Copy-Item .env.credentials.example .env.credentials
docker compose config --quiet
```

Set unique credentials in `.env.credentials`, and check dataset path, Kafka external host, ports, and the static Docker subnet `172.29.0.0/24` (change it in Compose and Doris config if it conflicts with your network).

## Start core platform

For an existing deployment, preserve all volumes and apply the idempotent PostgreSQL migration before restarting the HOT writer:

```powershell
docker compose stop hot-stream
docker compose run --rm postgres-schema
```

This keeps incompatible legacy tables; it does not delete them. The updated HOT job uses a new `hot-v3` checkpoint. After the COLD raw consumer catches up with retained Kafka data, run the HOT backfill below to rebuild the complete historical HOT aggregates.

```powershell
docker compose --profile tools --profile jobs build
docker compose up -d --build
docker compose ps
```

Build the custom Spark, Doris, Superset, and producer images. Services that use upstream images, including Grafana and Prometheus, are pulled when the stack starts. The default stack includes Kafka, Spark master/worker, both Kafka streaming consumers, PostgreSQL HOT, RustFS, Doris, Superset, Grafana, Prometheus, and exporters. One-shot schema/bucket initialization services are dependencies of their consumers. The producer is run separately:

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

The dashboards and monitoring services start with the default stack. Kafka UI remains optional:

```powershell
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
