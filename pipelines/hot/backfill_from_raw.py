#!/usr/bin/env python3
import argparse
import os
import sys
from pathlib import Path

from pyspark import StorageLevel
from pyspark.sql.functions import col, sum as sum_value, trim

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from postgres_sink import write_upserts
from spark_session import create_spark
from traffic_dimensions import TRAFFIC_DIMENSIONS
from traffic_events import build_window_aggregates, parse_event_payload, valid_traffic_events


def main():
    parser = argparse.ArgumentParser(description="Rebuild HOT minute aggregates from the complete RustFS raw history.")
    bucket = os.getenv("RUSTFS_BUCKET", "gavist5g")
    parser.add_argument("--input-path", default=os.getenv("RUSTFS_RAW_PATH", f"s3a://{bucket}/raw/traffic"))
    parser.add_argument("--table", default=os.getenv("HOT_TABLE", "hot.traffic_minute_agg"))
    parser.add_argument("--window", default=os.getenv("HOT_WINDOW", "1 minute"))
    args = parser.parse_args()

    spark = create_spark("gavist5g_hot_backfill")
    events = aggregates = None
    try:
        raw = spark.read.parquet(args.input_path)
        if "event_id" in raw.columns:
            keyed = raw.filter(col("event_id").isNotNull() & (trim(col("event_id")) != ""))
            unkeyed = raw.filter(col("event_id").isNull() | (trim(col("event_id")) == ""))
            raw = keyed.dropDuplicates(["event_id"]).unionByName(unkeyed)
        events = valid_traffic_events(parse_event_payload(raw)).persist(StorageLevel.MEMORY_AND_DISK)
        aggregates = build_window_aggregates(events, args.window).persist(StorageLevel.MEMORY_AND_DISK)
        aggregate_rows = aggregates.count()
        if not aggregate_rows:
            raise RuntimeError(f"No valid traffic events found in {args.input_path}")

        write_upserts(
            aggregates,
            args.table,
            ["window_start", "window_end", *TRAFFIC_DIMENSIONS, "traffic_bytes", "avg_rtt_ms", "event_count"],
            ["window_start", *TRAFFIC_DIMENSIONS],
        )
        event_count = aggregates.agg(sum_value("event_count")).first()[0]
        print(f"Rebuilt {aggregate_rows} HOT windows from {event_count} events into {args.table}", flush=True)
    finally:
        if aggregates is not None:
            aggregates.unpersist()
        if events is not None:
            events.unpersist()
        spark.stop()


if __name__ == "__main__":
    main()
