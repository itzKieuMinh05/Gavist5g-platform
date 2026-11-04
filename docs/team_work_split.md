# Work split for four team members

## Shared data contract

- Input: official CSV files under `data/Global` and `data/Local`.
- `Time` is event time, `Length` is bytes, and `ARTT` is RTT milliseconds.
- Dimensions: scope, service category/type, country, region, city, protocol, connection, and ISP (`Org`).
- Preserve `Source` and `Destination` in raw events, but do not use them in aggregates.
- The producer emits a deterministic `event_id`; both Spark paths consume the same Kafka topic with distinct checkpoints.
- Reconcile the accepted unique event count against the dataset manifest (currently about 913,987 rows); report excluded/invalid rows separately.

## Member 1 — Ingestion and data quality

**Ownership:** `ingestion/producer.py`, `ingestion/tests/`, Kafka topic/replay configuration.

- Add per-file counters for rows read, valid, rejected, and published.
- Validate headers, timestamp order, and numeric fields before publishing.
- Define safe resume/replay behavior around deterministic event IDs and Kafka keys.
- Keep producer schema and topic contract stable for the two consumer teams.

**Acceptance:** one-file and full-dataset runs report reconciliable counts; malformed input names the file and row; replaying the same input does not increase unique event IDs.

## Member 2 — Speed layer

**Ownership:** `pipelines/hot/`, `pipelines/postgres_sink.py`, PostgreSQL `hot` schema.

- Test event-time windows, watermark behavior, and official dataset dimensions.
- Verify idempotent upserts against the composite aggregation key and safe restart from checkpoints.
- Document accelerated replay and raw-Parquet backfill procedures.
- Provide HOT completeness queries and latency measurements for Superset dashboards.

**Acceptance:** full replay/backfill produces the expected unique event totals without duplicate aggregate keys; post-backfill streaming resumes for new data.

## Member 3 — Batch layer and warehouse

**Ownership:** `pipelines/cold/`, `pipelines/doris_sink.py`, RustFS raw/processed paths, Doris schema.

- Add raw/processed quality checks and reconcile Kafka offsets, Parquet records, and Doris aggregates.
- Validate partitioning, `event_id` deduplication, and Doris Unique Key repeat-load behavior.
- Plan incremental batch processing to replace the current full-prefix scan.
- Ensure cold events and aggregates are never written to PostgreSQL.

**Acceptance:** hourly, daily, and service summaries reconcile to the valid event count; a repeated batch has the same logical results; raw records retain original payload and Kafka lineage.

## Member 4 — Serving, observability, and integration

**Ownership:** `dashboards/`, `infrastructure/superset/`, Prometheus/Grafana configuration, `scripts/test_pipeline.ps1`, `benchmark/`, and operational docs.

- Build Superset views using PostgreSQL for recent metrics and Doris for historical analysis.
- Extend smoke/integration tests across Kafka, PostgreSQL, RustFS Parquet, and Doris.
- Add Prometheus coverage for Doris FE/BE and useful dashboard panels/alerts.
- Run repeatable benchmarks and document resource allocation, throughput, and reconciliation results.

**Acceptance:** tests use isolated topic/table/prefix names; dashboards query the intended HOT/COLD store; benchmark results identify dataset size, configuration, durations, and event counts.

## Coordination

1. Member 1 publishes the record/key contract before consumers change.
2. Members 2 and 3 work in parallel using the common event schema and dimensions in `pipelines/event_schema.py` and `pipelines/traffic_dimensions.py`.
3. Member 4 integrates smoke tests after the HOT and COLD schema changes stabilize.
4. The team signs off using unique event counts, min/max event time, representative dimensions, and repeat-run checks.
