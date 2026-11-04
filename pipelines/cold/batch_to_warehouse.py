#!/usr/bin/env python3
import argparse
import os
import re
import sys
from pathlib import Path

from pyspark import StorageLevel
from pyspark.sql.functions import avg, col, coalesce, count, from_json, hour, max as max_value, sum as sum_value, to_date, to_timestamp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from doris_sink import write_doris
from event_schema import EVENT_SCHEMA
from spark_session import create_spark
from traffic_dimensions import TRAFFIC_DIMENSIONS, filter_official_dataset_events, normalize_traffic_dimensions


def main():
    parser = argparse.ArgumentParser(description="Build historical traffic aggregates in Apache Doris.")
    bucket = os.getenv("RUSTFS_BUCKET", "gavist5g")
    parser.add_argument("--input-path", default=os.getenv("RUSTFS_RAW_PATH", f"s3a://{bucket}/raw/traffic"))
    parser.add_argument(
        "--processed-path",
        default=os.getenv("RUSTFS_PROCESSED_PATH", f"s3a://{bucket}/processed/lambda-v1/traffic"),
    )
    parser.add_argument("--table-suffix", default="", help="Optional suffix used for isolated smoke-test tables.")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9_]*", args.table_suffix):
        parser.error("--table-suffix may contain only lowercase letters, digits, and underscores")

    spark = create_spark("gavist5g_cold_batch")
    raw = spark.read.option("mergeSchema", "true").parquet(args.input_path)
    if "event_id" in raw.columns:
        keyed = raw.filter(col("event_id").isNotNull()).dropDuplicates(["event_id"])
        unkeyed = raw.filter(col("event_id").isNull())
        raw = keyed.unionByName(unkeyed)
    raw_metadata = [
        name for name in ("event_id", "kafka_topic", "kafka_partition", "kafka_offset", "kafka_timestamp")
        if name in raw.columns
    ]
    parsed = raw.select(
        *raw_metadata,
        from_json(col("raw_json"), EVENT_SCHEMA).alias("event"),
    ).select(*raw_metadata, "event.*")
    events = (
        parsed.withColumn(
            "event_time",
            coalesce(
                to_timestamp("event_time"),
                to_timestamp("timestamp"),
                to_timestamp("Time"),
                to_timestamp("_timestamp"),
            ),
        )
        .withColumn("traffic_volume", col("traffic_volume").cast("double"))
        .withColumn("latency_ms", col("latency_ms").cast("double"))
    )
    events = normalize_traffic_dimensions(events)
    events = (
        filter_official_dataset_events(events)
        .filter(
            col("event_time").isNotNull()
            & col("traffic_volume").isNotNull()
            & (col("traffic_volume") >= 0)
            & col("service_type").isNotNull()
        )
        .withColumn("event_date", to_date("event_time"))
        .withColumn("hour_bucket", hour("event_time"))
        .persist(StorageLevel.MEMORY_AND_DISK)
    )

    event_count = events.count()
    if event_count == 0:
        events.unpersist()
        spark.stop()
        raise RuntimeError(f"No valid traffic events found in {args.input_path}")

    events.write.mode("overwrite").partitionBy("event_date").parquet(args.processed_path)
    metrics = [
        sum_value("traffic_volume").alias("traffic_bytes"),
        avg("latency_ms").alias("avg_rtt_ms"),
        max_value("latency_ms").alias("peak_rtt_ms"),
        count("*").alias("event_count"),
    ]
    hourly = events.groupBy("event_date", "hour_bucket", *TRAFFIC_DIMENSIONS).agg(*metrics)
    daily = events.groupBy("event_date", *TRAFFIC_DIMENSIONS).agg(*metrics)
    service_summary = events.groupBy("dataset_scope", "service_category", "service_type").agg(*metrics)

    tables = (
        (hourly, f"{os.getenv('DORIS_DB', 'gavist5g_warehouse')}.traffic_hourly"),
        (daily, f"{os.getenv('DORIS_DB', 'gavist5g_warehouse')}.traffic_daily"),
        (service_summary, f"{os.getenv('DORIS_DB', 'gavist5g_warehouse')}.service_summary"),
    )
    try:
        for frame, table in tables:
            target = write_doris(frame, table, args.table_suffix)
            table_rows = frame.count()
            print(f"Loaded {table_rows} rows into Doris {target}", flush=True)
    finally:
        events.unpersist()
        spark.stop()
    print(f"Processed {event_count} unique valid events from {args.input_path}", flush=True)


if __name__ == "__main__":
    main()
