#!/usr/bin/env python3
import argparse
import os
import sys
from pathlib import Path

from pyspark.sql.functions import col, coalesce, concat_ws, date_format, lit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from spark_session import create_spark
from traffic_events import parse_event_payload, quarantine_traffic_events, valid_traffic_events


def parse_args():
    parser = argparse.ArgumentParser(description="Write Kafka events and lineage to RustFS raw Parquet.")
    parser.add_argument("--topic", default=os.getenv("KAFKA_TOPIC", "gavist5g_traffic"))
    parser.add_argument("--output-path", default=os.getenv("COLD_RAW_PATH", ""))
    parser.add_argument("--checkpoint", default=os.getenv("COLD_CHECKPOINT", "/tmp/spark-checkpoints/cold-raw"))
    parser.add_argument("--once", action="store_true")
    return parser.parse_args()


def read_kafka(spark, topic):
    return (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"))
        .option("subscribe", topic)
        .option("startingOffsets", "earliest")
        .load()
    )


def prepare_raw_events(kafka):
    return kafka.select(
        col("value").cast("string").alias("raw_json"),
        coalesce(
            col("key").cast("string"),
            concat_ws(":", col("topic"), col("partition").cast("string"), col("offset").cast("string")),
        ).alias("event_id"),
        col("topic").alias("kafka_topic"),
        col("partition").alias("kafka_partition"),
        col("offset").alias("kafka_offset"),
        col("timestamp").alias("kafka_timestamp"),
    )


def classify_raw_events(events):
    parsed = parse_event_payload(events)
    valid = valid_traffic_events(parsed, require_event_id=True).withColumn("record_status", lit("valid")).withColumn(
        "reject_reason", lit("")
    )
    classified = valid.unionByName(quarantine_traffic_events(parsed), allowMissingColumns=True)
    return (
        classified.withColumn(
            "event_date",
            coalesce(
                date_format(col("event_time"), "yyyy-MM-dd"),
                date_format(col("kafka_timestamp"), "yyyy-MM-dd"),
                lit("_unknown"),
            ),
        )
        .select(
            "raw_json",
            "event_id",
            "kafka_topic",
            "kafka_partition",
            "kafka_offset",
            "kafka_timestamp",
            "record_status",
            "reject_reason",
            "event_date",
        )
    )


def write_raw(events, output_path, checkpoint, once):
    writer = (
        events.writeStream.format("parquet")
        .outputMode("append")
        .option("path", output_path)
        .option("checkpointLocation", checkpoint)
        .partitionBy("record_status", "event_date")
    )
    return writer.trigger(availableNow=True).start() if once else writer.trigger(
        processingTime=os.getenv("COLD_PROCESSING_INTERVAL", "30 seconds")
    ).start()


def main():
    args = parse_args()
    bucket = os.getenv("RUSTFS_BUCKET", "gavist5g")
    output = args.output_path or f"s3a://{bucket}/raw/traffic"
    spark = create_spark("gavist5g_cold_raw_ingestion")
    try:
        events = classify_raw_events(prepare_raw_events(read_kafka(spark, args.topic)))
        write_raw(events, output, args.checkpoint, args.once).awaitTermination()
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
