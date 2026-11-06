#!/usr/bin/env python3
import argparse
import os
import sys
from pathlib import Path

from pyspark.sql.functions import coalesce, col, concat_ws

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from postgres_sink import write_upserts
from spark_session import create_spark
from traffic_dimensions import TRAFFIC_DIMENSIONS
from traffic_events import build_window_aggregates, parse_event_payload, valid_traffic_events


def write_batch(batch_df, _batch_id, table):
    if batch_df.isEmpty():
        return
    write_upserts(
        batch_df,
        table,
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


def main():
    parser = argparse.ArgumentParser(description="Kafka to PostgreSQL event-time traffic aggregation.")
    parser.add_argument("--topic", default=os.getenv("KAFKA_TOPIC", "gavist5g_traffic"))
    parser.add_argument("--checkpoint", default=os.getenv("HOT_CHECKPOINT", "/tmp/spark-checkpoints/hot-v3"))
    parser.add_argument("--table", default=os.getenv("HOT_TABLE", "hot.traffic_minute_agg"))
    parser.add_argument(
        "--starting-offsets",
        default=os.getenv("HOT_STARTING_OFFSETS", "earliest"),
        choices=("earliest", "latest"),
    )
    parser.add_argument("--once", action="store_true", help="Process available events and exit")
    args = parser.parse_args()

    spark = create_spark("gavist5g_hot_stream")
    source = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"))
        .option("subscribe", args.topic)
        .option("startingOffsets", "earliest" if args.once else args.starting_offsets)
        .load()
    )
    kafka_events = (
        source.select(
            coalesce(
                col("key").cast("string"),
                concat_ws(
                    ":",
                    col("topic").cast("string"),
                    col("partition").cast("string"),
                    col("offset").cast("string"),
                ),
            ).alias("event_id"),
            col("value").cast("string").alias("raw_json"),
        )
    )
    events = valid_traffic_events(parse_event_payload(kafka_events)).withWatermark(
        "event_time", os.getenv("HOT_WATERMARK", "2 minutes")
    )
    if not args.once:
        events = events.dropDuplicatesWithinWatermark(["event_id"])
    aggregates = build_window_aggregates(events, os.getenv("HOT_WINDOW", "1 minute"))
    writer = (
        aggregates.writeStream.outputMode("update" if args.once else "append")
        .foreachBatch(lambda batch_df, batch_id: write_batch(batch_df, batch_id, args.table))
        .option("checkpointLocation", args.checkpoint)
    )
    writer = writer.trigger(availableNow=True) if args.once else writer.trigger(
        processingTime=os.getenv("SPARK_PROCESSING_INTERVAL", "10 seconds")
    )
    query = writer.start()
    query.awaitTermination()


if __name__ == "__main__":
    main()
