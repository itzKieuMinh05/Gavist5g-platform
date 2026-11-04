#!/usr/bin/env python3
import os
import sys
import argparse
from pathlib import Path

from pyspark.sql.functions import coalesce, col, concat_ws, from_json, to_date, to_timestamp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from event_schema import EVENT_SCHEMA
from spark_session import create_spark


def main():
    parser = argparse.ArgumentParser(description="Stream Kafka events into partitioned raw Parquet on RustFS.")
    parser.add_argument("--topic", default=os.getenv("KAFKA_TOPIC", "gavist5g_traffic"))
    parser.add_argument("--output-path", default=os.getenv("COLD_RAW_PATH", ""))
    parser.add_argument("--checkpoint", default=os.getenv("COLD_CHECKPOINT", "/tmp/spark-checkpoints/cold-raw"))
    parser.add_argument("--once", action="store_true", help="Process available events and exit")
    args = parser.parse_args()

    spark = create_spark("gavist5g_cold_raw_ingestion")
    bucket = os.getenv("RUSTFS_BUCKET", "gavist5g")
    output_path = args.output_path or f"s3a://{bucket}/raw/traffic"
    kafka = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"))
        .option("subscribe", args.topic)
        .option("startingOffsets", "earliest")
        .load()
    )
    parsed = kafka.select(
        col("value").cast("string").alias("raw_json"),
        coalesce(
            col("key").cast("string"),
            concat_ws(
                ":",
                col("topic").cast("string"),
                col("partition").cast("string"),
                col("offset").cast("string"),
            ),
        ).alias("event_id"),
        col("topic").alias("kafka_topic"),
        col("partition").alias("kafka_partition"),
        col("offset").alias("kafka_offset"),
        col("timestamp").alias("kafka_timestamp"),
        from_json(col("value").cast("string"), EVENT_SCHEMA).alias("event"),
    ).select("raw_json", "event_id", "kafka_topic", "kafka_partition", "kafka_offset", "kafka_timestamp", "event.*")
    parsed = parsed.withColumn(
        "event_time",
        coalesce(
            to_timestamp("event_time"),
            to_timestamp("timestamp"),
            to_timestamp("Time"),
            to_timestamp("_timestamp"),
        ),
    ).filter(col("event_time").isNotNull()).withColumn("event_date", to_date("event_time"))
    writer = (
        parsed.writeStream.format("parquet")
        .outputMode("append")
        .option("path", output_path)
        .option("checkpointLocation", args.checkpoint)
        .partitionBy("event_date")
    )
    writer = writer.trigger(availableNow=True) if args.once else writer.trigger(
        processingTime=os.getenv("COLD_PROCESSING_INTERVAL", "30 seconds")
    )
    query = writer.start()
    query.awaitTermination()


if __name__ == "__main__":
    main()