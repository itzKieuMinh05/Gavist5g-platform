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


def _chunks(items, size):
    if size <= 0:
        yield items
        return
    for start in range(0, len(items), size):
        yield items[start : start + size]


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
    parser.add_argument(
        "--max-files-per-batch",
        type=int,
        default=0,
        help="Process at most this many raw Parquet files at a time; 0 processes all files together.",
    )
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9_]*", args.table_suffix):
        parser.error("--table-suffix may contain only lowercase letters, digits, and underscores")
    if args.max_files_per_batch < 0:
        parser.error("--max-files-per-batch cannot be negative")

    spark = create_spark("gavist5g_cold_batch")
    try:
        files, filesystem = _raw_files(spark, args.input_path)
        if not files:
            raise RuntimeError(f"No raw Parquet files found in {args.input_path}")

        manifest_dir = f"{args.processed_path.rstrip('/')}/_manifests"
        filesystem.mkdirs(spark._jvm.org.apache.hadoop.fs.Path(manifest_dir))
        pending = [path for path in files if not filesystem.exists(_manifest_path(spark, manifest_dir, path))]
        print(f"Raw files: total={len(files)}, pending={len(pending)}, already_committed={len(files) - len(pending)}", flush=True)
        if not pending:
            print("No unprocessed raw files.")
            return

        database = os.getenv("DORIS_DB", "gavist5g_warehouse")
        fact_table = f"{database}.traffic_event_fact"
        total_valid, total_rejected = 0, 0
        committed_batches = []
        fact_target = None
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

        for batch_files in _chunks(pending, args.max_files_per_batch):
            batch_id = _batch_id(batch_files)
            print(f"Starting batch {batch_id}: files={len(batch_files)}", flush=True)
            raw = events = quarantine = None
            try:
                raw = spark.read.option("mergeSchema", "true").parquet(*batch_files).persist(
                    StorageLevel.MEMORY_AND_DISK
                )
                events, quarantine = _validated_events(raw)
                events = events.withColumn("event_date", to_date("event_time")).withColumn(
                    "hour_bucket", hour("event_time")
                ).persist(StorageLevel.MEMORY_AND_DISK)
                quarantine = quarantine.persist(StorageLevel.MEMORY_AND_DISK)
                valid_count, rejected_count = events.count(), quarantine.count()
                print(f"Validated batch {batch_id}: valid={valid_count}, quarantined={rejected_count}", flush=True)

                if valid_count:
                    fact_events = events.select(*fact_columns)
                    fact_events.write.mode("overwrite").parquet(
                        f"{args.processed_path.rstrip('/')}/batch_id={batch_id}"
                    )
                    fact_target = write_doris(
                        fact_events,
                        fact_table,
                        args.table_suffix,
                        num_partitions=2,
                        batch_size=1000,
                    )

                if rejected_count:
                    quarantine.withColumn("batch_id", lit(batch_id)).write.mode("overwrite").parquet(
                        f"{args.processed_path.rstrip('/')}/quarantine/batch_id={batch_id}"
                    )

                total_valid += valid_count
                total_rejected += rejected_count
                committed_batches.append((batch_id, batch_files))
                print(f"Loaded batch {batch_id}: total_valid={total_valid}, total_quarantined={total_rejected}", flush=True)
            finally:
                for frame in (quarantine, events, raw):
                    if frame is not None:
                        frame.unpersist()

        if total_valid:
            _refresh_aggregates(spark, fact_target, args.table_suffix)

        for batch_id, batch_files in committed_batches:
            for raw_file in batch_files:
                _commit_manifest(
                    filesystem,
                    _manifest_path(spark, manifest_dir, raw_file),
                    batch_id,
                    raw_file,
                )

        batch_summary = committed_batches[0][0] if len(committed_batches) == 1 else f"{len(committed_batches)} batches"
        print(
            f"Committed {batch_summary}: valid={total_valid}, quarantined={total_rejected}, files={len(pending)}",
            flush=True,
        )
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
