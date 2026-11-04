#!/usr/bin/env python3
import os
import sys
import argparse
from pathlib import Path

from pyspark.sql.functions import avg, col, coalesce, concat_ws, count, from_json, sum as sum_value, to_timestamp, window

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from event_schema import EVENT_SCHEMA
from postgres_sink import write_upserts
from spark_session import create_spark
from traffic_dimensions import TRAFFIC_DIMENSIONS, filter_official_dataset_events, normalize_traffic_dimensions


def write_batch(batch_df, _batch_id, table, _once):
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
    events = (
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
            from_json(col("value").cast("string"), EVENT_SCHEMA).alias("event"),
        )
        .select("event_id", "event.*")
        .withColumn("event_time", coalesce(to_timestamp("event_time"), to_timestamp("timestamp"), to_timestamp("Time"), to_timestamp("_timestamp")))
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
        .withWatermark("event_time", os.getenv("HOT_WATERMARK", "2 minutes"))
    )
    if not args.once:
        events = events.dropDuplicatesWithinWatermark(["event_id"])
    aggregates = events.groupBy(
        window(col("event_time"), os.getenv("HOT_WINDOW", "1 minute")),
        *[col(dimension) for dimension in TRAFFIC_DIMENSIONS],
    ).agg(
        sum_value("traffic_volume").alias("traffic_bytes"),
        avg("latency_ms").alias("avg_rtt_ms"),
        count("*").alias("event_count"),
    ).select(
        col("window.start").alias("window_start"),
        col("window.end").alias("window_end"),
        *TRAFFIC_DIMENSIONS,
        "traffic_bytes",
        "avg_rtt_ms",
        "event_count",
    )
    writer = (
        aggregates.writeStream.outputMode("update" if args.once else "append")
        .foreachBatch(lambda batch_df, batch_id: write_batch(batch_df, batch_id, args.table, args.once))
        .option("checkpointLocation", args.checkpoint)
    )
    writer = writer.trigger(availableNow=True) if args.once else writer.trigger(
        processingTime=os.getenv("SPARK_PROCESSING_INTERVAL", "10 seconds")
    )
    query = writer.start()
    query.awaitTermination()


if __name__ == "__main__":
    main()