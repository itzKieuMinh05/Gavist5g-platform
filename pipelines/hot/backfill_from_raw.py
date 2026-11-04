#!/usr/bin/env python3
import argparse
import os
import sys
from pathlib import Path

from pyspark.sql.functions import avg, col, coalesce, count, from_json, sum as sum_value, to_timestamp, window

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from event_schema import EVENT_SCHEMA
from postgres_sink import write_upserts
from spark_session import create_spark
from traffic_dimensions import TRAFFIC_DIMENSIONS, filter_official_dataset_events, normalize_traffic_dimensions


def main():
    parser = argparse.ArgumentParser(description="Rebuild HOT minute aggregates from the complete RustFS raw history.")
    bucket = os.getenv("RUSTFS_BUCKET", "gavist5g")
    parser.add_argument("--input-path", default=os.getenv("RUSTFS_RAW_PATH", f"s3a://{bucket}/raw/traffic"))
    parser.add_argument("--table", default=os.getenv("HOT_TABLE", "hot.traffic_minute_agg"))
    parser.add_argument("--window", default=os.getenv("HOT_WINDOW", "1 minute"))
    args = parser.parse_args()

    spark = create_spark("gavist5g_hot_backfill")
    raw = spark.read.parquet(args.input_path)
    if "event_id" in raw.columns:
        keyed = raw.filter(col("event_id").isNotNull()).dropDuplicates(["event_id"])
        unkeyed = raw.filter(col("event_id").isNull())
        raw = keyed.unionByName(unkeyed)
    events = (
        raw.select(from_json(col("raw_json"), EVENT_SCHEMA).alias("event"))
        .select("event.*")
        .withColumn(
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
    events = filter_official_dataset_events(normalize_traffic_dimensions(events)).filter(
        col("event_time").isNotNull()
        & col("traffic_volume").isNotNull()
        & (col("traffic_volume") >= 0)
        & col("service_type").isNotNull()
    )
    aggregates = (
        events.groupBy(
            window(col("event_time"), args.window),
            *[col(dimension) for dimension in TRAFFIC_DIMENSIONS],
        )
        .agg(
            sum_value("traffic_volume").alias("traffic_bytes"),
            avg("latency_ms").alias("avg_rtt_ms"),
            count("*").alias("event_count"),
        )
        .select(
            col("window.start").alias("window_start"),
            col("window.end").alias("window_end"),
            *TRAFFIC_DIMENSIONS,
            "traffic_bytes",
            "avg_rtt_ms",
            "event_count",
        )
    )
    aggregate_rows = aggregates.count()
    if aggregate_rows == 0:
        raise RuntimeError(f"No valid traffic events found in {args.input_path}")

    write_upserts(
        aggregates,
        args.table,
        [
            "window_start",
            "window_end",
            *TRAFFIC_DIMENSIONS,
            "traffic_bytes",
            "avg_rtt_ms",
            "event_count",
        ],
        ["window_start", *TRAFFIC_DIMENSIONS],
    )
    event_count = aggregates.agg(sum_value("event_count")).first()[0]
    print(
        f"Rebuilt {aggregate_rows} HOT windows from {event_count} valid events into {args.table}",
        flush=True,
    )
    spark.stop()


if __name__ == "__main__":
    main()
