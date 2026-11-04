# GAVIST 5G Traffic Analytics Platform

> A Lambda Architecture-based platform for streaming and historical analytics of 5G traffic.

The platform replays CSV traffic data through Apache Kafka and processes the stream along two independent paths:

- **Speed layer:** Spark Structured Streaming writes recent traffic aggregates to PostgreSQL.
- **Batch layer:** Spark Structured Streaming stores raw events as Parquet in RustFS. A separate Spark batch job transforms the data and loads historical aggregates into Apache Doris.
- **Dashboards and monitoring:** Apache Superset queries PostgreSQL and Doris. Prometheus scrapes service metrics, which Grafana can visualize.

PostgreSQL is used for HOT data, RustFS for raw and processed Parquet, and Doris for historical OLAP data. Superset metadata uses SQLite in a persistent Docker volume for this single-instance development setup; use a separate metadata database for production or multiple Superset instances.

## Architecture

```text
CSV -> Python Producer -> Kafka
                         ├─ Speed: Spark Structured Streaming -> PostgreSQL -> Superset
                         └─ Batch: Spark Structured Streaming -> RustFS raw Parquet
                                  -> Spark batch -> RustFS processed Parquet
                                               └-> Apache Doris -> Superset

Prometheus -> Kafka / Spark / Doris / infrastructure metrics -> Grafana
```

## Technology stack

| Component | Technology | Purpose |
|---|---|---|
| Ingestion | Python, Apache Kafka | Replay and distribute traffic events |
| Stream processing | Apache Spark Structured Streaming | Process Kafka events for HOT and COLD paths |
| HOT storage | PostgreSQL | Recent traffic aggregates |
| Object storage | RustFS (S3-compatible) | Raw and processed Parquet |
| Batch processing | Apache Spark | Transform historical data |
| Data warehouse | Apache Doris | Historical aggregates and OLAP queries |
| Dashboards | Apache Superset | Visualize PostgreSQL and Doris data |
| Monitoring | Prometheus, Grafana | Collect and visualize service metrics |
| Local deployment | Docker, Docker Compose | Run the platform and its dependencies |

## Requirements

- Docker Desktop with Linux containers and WSL 2 on Windows, or Docker Engine on Linux.
- Docker Compose v2.
- PowerShell on Windows or a compatible shell.
- Recommended: 16 GB of RAM, with approximately 12–14 GB available to Docker.
- CSV dataset files in the host directory configured by `DATASET_HOST_DIR`.

On a 16 GB machine, enable dashboard and monitoring profiles only when needed, and avoid running batch ETL alongside other memory-intensive workloads.

## Getting started

### 1. Get the source code

```powershell
git clone <YOUR_REPOSITORY_URL>
Set-Location .\gavist5g-platform
```

### 2. Configure environment variables

Create `.env` from the example if it does not exist, then set your own credentials:

```powershell
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
}
notepad .env
```

Important settings include:

| Variable | Purpose |
|---|---|
| `DATASET_HOST_DIR` | Host directory containing CSV files; defaults to `./data` |
| `REPLAY_SPEED` | `0` for fastest replay; `1` for event-time pacing |
| `KAFKA_EXTERNAL_HOST` | Kafka address for clients connecting from outside Docker |
| `RUSTFS_ACCESS_KEY`, `RUSTFS_SECRET_KEY`, `RUSTFS_BUCKET` | RustFS access and bucket settings |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | PostgreSQL settings |
| `DORIS_USER`, `DORIS_PASSWORD`, `DORIS_DB` | Doris settings |
| `SUPERSET_SECRET_KEY` | Superset application secret |
| `SUPERSET_ADMIN_PASSWORD`, `GRAFANA_ADMIN_PASSWORD` | Dashboard administrator credentials |

Do not commit `.env` or real credentials. Keep `.env.example` free of secrets.

### 3. Validate and start the core platform

```powershell
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

This starts the core Kafka, Spark, PostgreSQL, RustFS, and Doris services and the HOT and raw-COLD streaming jobs. This command builds the project’s Spark and Doris images. It does not enable the optional `analytics` or `monitoring` profiles.

Initialization services such as `kafka-init`, `rustfs-init`, `postgres-schema`, and `doris-init` may show `Exited (0)` after successful completion. Check the long-running services and logs:

```powershell
docker compose ps
docker compose logs --tail=80 hot-stream cold-raw-stream
docker compose logs --tail=80 doris-fe doris-be doris-init
```

### 4. Start dashboards and monitoring

Grafana and Prometheus use prebuilt images; Superset is built from `infrastructure/superset/Dockerfile`. Start the optional services with both profiles enabled:

```powershell
docker compose --profile analytics --profile monitoring up -d --build
docker compose --profile analytics --profile monitoring ps
```

Grafana and Superset belong to the `analytics` profile. Prometheus and its exporters belong to `monitoring`. Without the relevant profile, these optional services are not started.

To run Kafka UI separately:

```powershell
docker compose --profile tools up -d kafka-ui
```

Avoid running `up` for the entire `tools` profile: it also contains one-shot tools such as the dataset producer.

### 5. Run the pipeline smoke test

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\test_pipeline.ps1
```

The script validates the Compose configuration and exercises the HOT and COLD paths with six sample records and isolated test resources. Run it when another replay or benchmark is not using the same Spark services.

## Process the dataset

### 1. Prepare and replay the CSV files

Put the CSV files in `DATASET_HOST_DIR` (default: `./data`), then run:

```powershell
docker compose --profile tools run --rm data-producer
```

The producer publishes events to Kafka. The pipeline uses fields such as `Time`, `Length`, and `ARTT` for event time, traffic volume, and RTT, and retains event dimensions and raw payload data for downstream processing. Each Spark consumer has its own checkpoint and processes the same Kafka stream.

### 2. Wait for raw ingestion to finish

Wait for `cold-raw-stream` to consume the replay before starting the batch job. Starting the batch too early can result in incomplete historical data.

```powershell
docker compose logs -f hot-stream cold-raw-stream
```

### 3. Run historical batch processing

After raw ingestion has caught up:

```powershell
docker compose --profile jobs run --use-aliases --rm cold-batch
```

The batch job reads `s3a://<bucket>/raw/traffic`, deduplicates events by `event_id`, writes processed Parquet under `processed/lambda-v1/traffic/`, and loads the `traffic_hourly`, `traffic_daily`, and `service_summary` tables into Doris. The batch currently reads the full raw prefix; benchmark it before increasing the dataset size.

For fast historical replay, some events may be missed by the streaming watermark. After raw ingestion has caught up, pause the HOT stream while backfilling from RustFS:

```powershell
docker compose stop hot-stream
docker compose --profile jobs run --use-aliases --rm hot-backfill
docker compose start hot-stream
```

## Service endpoints

| Service | Address | Notes |
|---|---|---|
| Kafka | `localhost:9092` | Event ingestion |
| Kafka UI | `http://localhost:8081` | Optional; `tools` profile |
| Spark Master UI | `http://localhost:8088` | Spark applications and workers |
| RustFS API | `http://localhost:9000` | S3-compatible storage |
| RustFS Console | `http://localhost:9001` | Browse stored objects |
| PostgreSQL | `localhost:5432` | HOT aggregates |
| Doris FE web UI | `http://localhost:8030` | Web frontend; `DORIS_FE_HTTP_PORT` |
| Doris SQL | `localhost:9030` | MySQL protocol for SQL clients; `DORIS_FE_QUERY_PORT` |
| Superset | `http://localhost:8085` | PostgreSQL and Doris dashboards |
| Grafana | `http://localhost:3000` | PostgreSQL and Prometheus |
| Prometheus | `http://localhost:9090` | Metrics; `monitoring` profile |

Ports can be changed through `.env`. Connect to Doris from a SQL client such as DBeaver using the MySQL driver, host `localhost`, port `9030`, and the Doris database/user/password from `.env`. Superset registers PostgreSQL and Doris datasources during initialization. Grafana is provisioned with PostgreSQL and Prometheus datasources. Prometheus collects metrics; it does not store traffic events.

The Doris client service is available inside the Compose network:

```powershell
docker compose --profile tools run --rm doris-client --host=doris-fe --port=9030 --user=gavist5g --database=gavist5g_warehouse --execute "SELECT * FROM traffic_hourly ORDER BY event_date DESC, hour_bucket DESC LIMIT 20"
```

Adjust the username and database to match `.env`.

## Spark session

Pipelines share [`create_spark`](./pipelines/spark_session.py) so jobs use the project’s common Spark configuration:

```python
spark = create_spark("my_job")
df = spark.read.parquet("s3a://bucket/path")
spark.stop()
```

Spark driver/executor memory, Kafka connectors, and network settings are configured by Docker Compose and `spark-submit`.

## Benchmark

Follow the runbook in [`benchmark/README.md`](./benchmark/README.md). For comparable results, use the same dataset and Docker resource allocation, and record producer duration, Spark batch duration, row counts, and peak resource usage.

## Persistence and troubleshooting

Check service health, logs, and Compose configuration with:

```powershell
docker compose ps
docker compose logs --tail=100 <service>
docker compose config --quiet
```

Normal shutdown preserves named volumes:

```powershell
docker compose down
```

To remove all persisted project data and start from a clean state:

```powershell
docker compose down --volumes --remove-orphans
docker compose build --no-cache
docker compose up -d --build
docker compose --profile analytics --profile monitoring up -d
```

**Warning:** `docker compose down --volumes` permanently deletes named volumes, including Kafka data, PostgreSQL data, RustFS objects, Doris data, Superset home, Grafana/Prometheus state, and Spark checkpoints.

For deployments with existing data, run database migrations explicitly before starting the updated services. Do not remove persistent volumes as a substitute for migration.

## Project structure

```text
ingestion/                         Python Kafka producer
pipelines/hot/                     HOT streaming and PostgreSQL sink
pipelines/cold/                    Raw Parquet and Doris batch ETL
infrastructure/postgres/           PostgreSQL schema and migrations
infrastructure/doris/              Doris images, configuration, and initialization
infrastructure/superset/           Superset image and configuration
infrastructure/grafana/            Grafana datasource and dashboard provisioning
infrastructure/prometheus/         Prometheus scrape configuration
scripts/test_pipeline.ps1          Isolated pipeline smoke test
benchmark/                         Benchmark runbook
docs/                              Architecture and deployment documentation
docker-compose.yml                 Services, profiles, and persistent volumes
.env.example                       Environment variable template
```
