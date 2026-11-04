# Lambda Architecture

The platform implements two independent consumers of the same Kafka topic. PostgreSQL serves recent aggregates; RustFS retains Parquet for replay and batch processing; Apache Doris serves historical OLAP. Apache Superset connects to PostgreSQL and Doris, while Prometheus and Grafana monitor service health and metrics.

```mermaid
flowchart LR
    CSV[Official CSV dataset] --> Producer[Python Producer]
    Producer --> Kafka[Kafka KRaft topic]
    Kafka --> Hot[Spark Structured Streaming - Speed]
    Hot --> PG[(PostgreSQL hot aggregates)]
    PG --> Superset[Superset realtime dashboards]
    Kafka --> RawStream[Spark Structured Streaming - raw]
    RawStream --> Raw[(RustFS raw Parquet)]
    Raw --> Batch[Spark batch ETL]
    Batch --> Processed[(RustFS processed Parquet)]
    Batch --> Doris[(Apache Doris OLAP)]
    Doris --> Superset
    Prometheus[Prometheus] --> Grafana[Grafana]
```

## Speed layer

The producer normalizes `Time`, `Length`, and `ARTT` into event time, traffic bytes, and RTT milliseconds, and emits deterministic `event_id` keys. Spark Structured Streaming consumes Kafka independently, deduplicates by Kafka key within the watermark horizon, applies event-time windows, and upserts minute aggregates into PostgreSQL `hot.traffic_minute_agg`. The composite primary key matches the aggregation dimensions and window start, so sink retries update rather than duplicate rows. The raw-history backfill deduplicates keyed records across the complete RustFS prefix. Superset and Grafana can query this recent-data store.

For accelerated historical replays, Kafka partitions can advance at different event-time rates and the watermark may discard late rows. Once the cold raw consumer has caught up, pause the hot stream and run `hot-backfill` from RustFS raw Parquet. Resume the stream afterward.

## Batch layer

A second Spark Structured Streaming query has its own checkpoint and consumes the same topic independently. It preserves the source JSON, event ID, and Kafka topic/partition/offset/timestamp in date-partitioned Parquet at `raw/traffic/`. Spark batch merges compatible Parquet schemas, deduplicates keyed events, normalizes dataset dimensions, and writes curated Parquet beneath `processed/lambda-v1/traffic/`. It produces hourly and daily aggregates by date/time, scope, service, location, protocol, connection, and ISP, plus a service summary.

RustFS Console lists object metadata but does not render Parquet rows. The Parquet schema and Kafka lineage are stored in the files; Spark is the query path for raw data. Doris catalogs the curated aggregate tables, not the raw Parquet prefix.

The aggregate tables are loaded into Apache Doris over its MySQL-compatible JDBC endpoint. Doris Unique Key tables use merge-on-write for repeatable loads; date-based tables use monthly dynamic partitions and one replica for this single-node development stack. PostgreSQL receives no cold data. The dataset provides bytes and RTT measurements, not directly measured throughput.

## Serving and operations

- **PostgreSQL:** HOT minute aggregates only; schema keys make retries idempotent.
- **RustFS:** durable raw and processed Parquet; raw records retain Kafka lineage metadata.
- **Apache Doris:** historical OLAP aggregate tables; Superset connects through the MySQL protocol.
- **Superset metadata:** SQLite on its persistent home volume for this single-instance development deployment; use a dedicated production metadata database for multi-instance deployments.
- **Kafka:** replay buffer with configurable retention. Both Spark consumers use independent checkpoints, so either path can restart independently within the retained range.
- **Monitoring:** Prometheus scrapes Kafka, Spark, Doris FE/BE, and infrastructure exporters; Grafana reads Prometheus and PostgreSQL.

Schema initialization preserves incompatible legacy PostgreSQL tables under legacy names. Existing RustFS data is not deleted; the new processed output uses a versioned prefix. Never use `docker compose down -v` unless you intend to delete persistent data.
