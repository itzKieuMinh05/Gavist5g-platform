# Service configuration

Non-secret settings are declared directly in `docker-compose.yml`. Runtime credentials belong in the ignored local `.env.credentials`, created from `.env.credentials.example`.

## Kafka

Kafka 7.6.1 runs as a single KRaft broker for development. The default topic is `gavist5g_traffic`, with configurable partitions and 24-hour retention. Producer keys use deterministic `event_id` values. HOT and COLD consumers maintain independent Spark checkpoints.

## Spark

Spark 3.5.1 uses the matching Structured Streaming Kafka connector, Hadoop AWS 3.3.4/AWS SDK for RustFS, PostgreSQL JDBC through `psycopg2`, and MySQL Connector/J 8.4.0 for Doris. Worker/driver memory, cores, processing intervals, event-time windows, and watermarks are configurable. No Iceberg or Trino runtime is installed.

## RustFS

Spark uses the internal S3 endpoint `http://rustfs:9000`. Raw events are appended as date-partitioned Parquet under `raw/traffic/`, with event ID and Kafka lineage columns. Batch output is written beneath `processed/lambda-v1/traffic/` in the same bucket. A dedicated output prefix prevents the new pipeline from overwriting older processed objects.

## PostgreSQL

PostgreSQL 16 is HOT-only for the active pipeline. `hot.traffic_minute_agg` uses a composite primary key across window and traffic dimensions; the sink uses `INSERT ... ON CONFLICT DO UPDATE`. The idempotent schema migration preserves older incompatible tables rather than dropping them.

## Apache Doris

Doris FE and BE 3.0.7 provide the historical OLAP warehouse. Spark writes through the MySQL-compatible FE endpoint. Hourly/daily tables use monthly dynamic partitions and Unique Key merge-on-write; `service_summary` is also a Unique Key table. Replication is one for the local single-BE environment. FE/BE metadata and data are persisted in named volumes.

## Superset and Grafana

Superset 3.1.1 uses a persistent SQLite metadata file for this single-instance development stack and registers both PostgreSQL HOT and Doris COLD datasources. The PyMySQL driver is installed in its image. Do not scale this SQLite setup to multiple Superset workers; configure a dedicated production metadata DB for that deployment.

Grafana 11.0.0 is provisioned with PostgreSQL and Prometheus. Prometheus 2.54.1 scrapes Kafka Exporter, Spark master/worker/apps, Doris FE/BE, Node Exporter, cAdvisor, and Grafana.

## Compose profiles

- `tools`: Kafka UI, producer and Doris client.
- `jobs`: one-shot HOT backfill and COLD batch jobs.

Grafana, Superset, Prometheus, and exporters are part of the default stack. Upstream images are pulled; the project builds its custom images.

Airflow, Trino, Iceberg, Hive Metastore, and MariaDB are not used by this architecture.
