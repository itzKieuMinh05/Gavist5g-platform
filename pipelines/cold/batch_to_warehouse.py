#!/usr/bin/env python3
import argparse
import hashlib
import os
import re
import sys
from pathlib import Path

from pyspark import StorageLevel
from pyspark.sql.functions import avg, col, count, hour, lit, max as max_value, sum as sum_value, to_date, trim

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from doris_sink import read_doris, write_doris
from spark_session import create_spark
from traffic_dimensions import TRAFFIC_DIMENSIONS
from traffic_events import parse_event_payload, quarantine_traffic_events, valid_traffic_events


LINEAGE_TYPES = {
    "event_id": "string",
    "kafka_topic": "string",
    "kafka_partition": "int",
    "kafka_offset": "long",
    "kafka_timestamp": "timestamp",
}


def _raw_files(spark, input_path):
    root = spark._jvm.org.apache.hadoop.fs.Path(input_path)
    filesystem = root.getFileSystem(spark._jsc.hadoopConfiguration())
    if not filesystem.exists(root):
        raise FileNotFoundError(f"Raw input path does not exist: {input_path}")

    files, pending = [], [root]
    while pending:
        for status in filesystem.listStatus(pending.pop()):
            path, name = status.getPath(), status.getPath().getName()
            if status.isDirectory() and not name.startswith(("_", ".")):
                pending.append(path)
            elif status.isFile() and name.endswith(".parquet"):
                files.append(path.toString())
    return sorted(files), filesystem


def _manifest_path(spark, manifest_dir, raw_file):
    digest = hashlib.sha256(raw_file.encode()).hexdigest()
    return spark._jvm.org.apache.hadoop.fs.Path(f"{manifest_dir}/{digest}.done")


def _batch_id(files):
    return hashlib.sha256("\n".join(files).encode()).hexdigest()[:24]


def _commit_manifest(filesystem, marker, batch_id, raw_file):
    output = filesystem.create(marker, False)
    try:
        output.write(f"batch_id={batch_id}\nraw_file={raw_file}\n".encode())
    finally:
        output.close()


def _validated_events(raw):
    for name, data_type in LINEAGE_TYPES.items():
        if name not in raw.columns:
            raw = raw.withColumn(name, lit(None).cast(data_type))
    for name, default in (("record_status", "valid"), ("reject_reason", "")):
        if name not in raw.columns:
            raw = raw.withColumn(name, lit(default))

    keyed = raw.filter(col("event_id").isNotNull() & (trim(col("event_id")) != ""))
    unkeyed = raw.filter(col("event_id").isNull() | (trim(col("event_id")) == ""))
    raw = keyed.dropDuplicates(["event_id"]).unionByName(unkeyed)
    events = parse_event_payload(raw)
    return (
        valid_traffic_events(events, require_event_id=True),
        quarantine_traffic_events(events),
    )


def _refresh_aggregates(spark, fact_table, suffix):
    fact = read_doris(spark, fact_table)
    for dimension in TRAFFIC_DIMENSIONS:
        fact = fact.withColumn(dimension, trim(col(dimension)))
    fact = fact.persist(StorageLevel.MEMORY_AND_DISK)
    metrics = [
        sum_value("traffic_bytes").alias("traffic_bytes"),
        avg("latency_ms").alias("avg_rtt_ms"),
        max_value("latency_ms").alias("peak_rtt_ms"),
        count("*").alias("event_count"),
    ]
    tables = (
        (fact.groupBy("event_date", "hour_bucket", *TRAFFIC_DIMENSIONS).agg(*metrics), "traffic_hourly"),
        (fact.groupBy("event_date", *TRAFFIC_DIMENSIONS).agg(*metrics), "traffic_daily"),
        (fact.groupBy("dataset_scope", "service_category", "service_type").agg(*metrics), "service_summary"),
    )
    try:
        database = os.getenv("DORIS_DB", "gavist5g_warehouse")
        for rows, table in tables:
            target = write_doris(rows, f"{database}.{table}", suffix)
            print(f"Refreshed Doris table {target}", flush=True)
    finally:
        fact.unpersist()


def main():
    bucket = os.getenv("RUSTFS_BUCKET", "gavist5g")
    parser = argparse.ArgumentParser(description="Load new RustFS raw files into Doris.")
    parser.add_argument("--input-path", default=os.getenv("RUSTFS_RAW_PATH", f"s3a://{bucket}/raw/traffic"))
    parser.add_argument(
        "--processed-path",
        default=os.getenv("RUSTFS_PROCESSED_PATH", f"s3a://{bucket}/processed/lambda-v1/traffic"),
    )
    parser.add_argument("--table-suffix", default="", help="Write to pre-created Doris tables with this suffix.")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9_]*", args.table_suffix):
        parser.error("--table-suffix may contain only lowercase letters, digits, and underscores")

    spark = create_spark("gavist5g_cold_batch")
    raw = events = quarantine = None
    try:
        files, filesystem = _raw_files(spark, args.input_path)
        if not files:
            raise RuntimeError(f"No raw Parquet files found in {args.input_path}")

        manifest_dir = f"{args.processed_path.rstrip('/')}/_manifests"
        filesystem.mkdirs(spark._jvm.org.apache.hadoop.fs.Path(manifest_dir))
        pending = [path for path in files if not filesystem.exists(_manifest_path(spark, manifest_dir, path))]
        if not pending:
            print("No unprocessed raw files.")
            return

        batch_id = _batch_id(pending)
        raw = spark.read.option("mergeSchema", "true").parquet(*pending).persist(StorageLevel.MEMORY_AND_DISK)
        events, quarantine = _validated_events(raw)
        events = events.withColumn("event_date", to_date("event_time")).withColumn(
            "hour_bucket", hour("event_time")
        ).persist(StorageLevel.MEMORY_AND_DISK)
        quarantine = quarantine.persist(StorageLevel.MEMORY_AND_DISK)
        valid_count, rejected_count = events.count(), quarantine.count()

        database = os.getenv("DORIS_DB", "gavist5g_warehouse")
        fact_table = f"{database}.traffic_event_fact"
        if valid_count:
            fact_columns = [
                "event_id",
                "event_time",
                "event_date",
                "hour_bucket",
                *TRAFFIC_DIMENSIONS,
                col("traffic_volume").alias("traffic_bytes"),
                "latency_ms",
                *[name for name in LINEAGE_TYPES if name != "event_id"],
            ]
            events.select(*fact_columns).write.mode("overwrite").parquet(
                f"{args.processed_path.rstrip('/')}/batch_id={batch_id}"
            )
            target = write_doris(events.select(*fact_columns), fact_table, args.table_suffix)
            _refresh_aggregates(spark, target, args.table_suffix)

        if rejected_count:
            quarantine.withColumn("batch_id", lit(batch_id)).write.mode("overwrite").parquet(
                f"{args.processed_path.rstrip('/')}/quarantine/batch_id={batch_id}"
            )

        for raw_file in pending:
            _commit_manifest(
                filesystem,
                _manifest_path(spark, manifest_dir, raw_file),
                batch_id,
                raw_file,
            )
        print(
            f"Committed {batch_id}: valid={valid_count}, quarantined={rejected_count}, files={len(pending)}",
            flush=True,
        )
    finally:
        for frame in (quarantine, events, raw):
            if frame is not None:
                frame.unpersist()
        spark.stop()


if __name__ == "__main__":
    main()
