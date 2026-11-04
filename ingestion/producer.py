#!/usr/bin/env python3
import argparse
import csv
import heapq
import itertools
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from dateutil import parser as date_parser
from kafka import KafkaProducer


DEFAULT_TIMESTAMP_KEYS = [
    "timestamp",
    "event_time",
    "time",
    "datetime",
    "ts",
    "record_time",
    "eventTimestamp",
]
VIDEO_SERVICES = ("PrimeVideo", "YouTube", "Netflix", "Crave")
GAMING_SERVICES = ("LOL", "TFT", "VAL")


def parse_timestamp(raw_value, timezone_name=None):
    if raw_value is None or raw_value == "":
        raise ValueError("Empty timestamp value")

    if isinstance(raw_value, (int, float)):
        if raw_value > 1_000_000_000_000:
            raw_value = raw_value / 1000.0
        return datetime.fromtimestamp(float(raw_value), tz=timezone.utc)

    text = str(raw_value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        value = date_parser.parse(text)
    if value.tzinfo is None:
        value = value.replace(tzinfo=ZoneInfo(timezone_name or os.getenv("DATASET_TIMEZONE", "UTC")))
    return value.astimezone(timezone.utc)


def discover_timestamp_key(row):
    keys = {str(key).strip().casefold(): key for key in row}
    for candidate in DEFAULT_TIMESTAMP_KEYS:
        key = keys.get(candidate.casefold())
        if key is not None and row[key] not in (None, ""):
            return key
    return None


def infer_dataset_metadata(path, dataset_root):
    relative = path.relative_to(dataset_root)
    parts = relative.parts
    scope = parts[0] if parts and parts[0].casefold() in {"global", "local"} else ""
    category_index = next(
        (index for index, part in enumerate(parts) if part.casefold() in {"video streaming", "online gaming"}),
        None,
    )
    category = parts[category_index] if category_index is not None else ""
    stem = re.sub(r"agg$", "", path.stem, flags=re.IGNORECASE)
    services = VIDEO_SERVICES if category.casefold() == "video streaming" else GAMING_SERVICES

    service_type = ""
    if category_index is not None and category_index + 2 < len(parts):
        service_type = parts[category_index + 1]
    if not service_type:
        service_type = next((name for name in services if stem.casefold().startswith(name.casefold())), "")
    if not service_type:
        service_type = stem
    return scope, category, service_type


def iter_csv_rows(path, dataset_root):
    scope, category, service_type = infer_dataset_metadata(path, dataset_root)
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        first_row = next(reader, None)
        if first_row is None:
            return
        timestamp_key = discover_timestamp_key(first_row)
        if timestamp_key is None:
            print(f"Skipping CSV without a recognized timestamp column: {path}", file=sys.stderr)
            return

        previous_time = None
        for sequence, raw_row in enumerate(itertools.chain((first_row,), reader)):
            row = {
                str(key).strip(): value.strip() if isinstance(value, str) else value
                for key, value in raw_row.items()
                if key is not None
            }
            key = discover_timestamp_key(row)
            if key is None:
                continue
            event_time = parse_timestamp(row[key])
            if previous_time is not None and event_time < previous_time:
                raise ValueError(f"Timestamps are not sorted in {path} at CSV row {sequence + 2}")
            previous_time = event_time

            normalized = {name.casefold(): name for name in row}

            def value(name):
                column = normalized.get(name.casefold())
                return row.get(column) if column else None

            volume = value("traffic_volume") or value("Length")
            latency = value("latency_ms") or value("ARTT")
            source_ip = value("source_ip") or value("Source")
            destination_ip = value("destination_ip") or value("Destination")
            row.update(
                {
                    "timestamp": event_time.isoformat(),
                    "event_time": event_time.isoformat(),
                    "_timestamp": event_time.isoformat(),
                    "dataset_scope": scope,
                    "service_category": category,
                    "service_type": value("service_type") or service_type,
                    "traffic_volume": volume,
                    "latency_ms": latency,
                    "protocol": value("protocol") or "",
                    "connection": value("connection") or "",
                    "org": value("org") or "",
                    "city": value("city") or "",
                    "region": value("region") or "",
                    "country": value("country") or "",
                    "longitude": value("longitude") or "",
                    "latitude": value("latitude") or "",
                    "source_ip": source_ip or "",
                    "destination_ip": destination_ip or "",
                    "source_file": path.relative_to(dataset_root).as_posix(),
                    "sequence": sequence,
                }
            )
            yield row


def load_rows(dataset_dir):
    root = Path(dataset_dir).resolve()
    if root.is_file():
        if root.suffix.casefold() != ".csv":
            raise ValueError(f"Dataset file must be a CSV: {root}")
        dataset_root = root.parent
        files = [root]
    elif root.is_dir():
        dataset_root = root
        files = sorted(root.rglob("*.csv"))
    else:
        raise FileNotFoundError(f"Dataset path does not exist: {root}")
    iterators = [iter_csv_rows(path, dataset_root) for path in files]
    return heapq.merge(*iterators, key=lambda row: row["_timestamp"])


def build_producer(bootstrap_servers):
    return KafkaProducer(
        bootstrap_servers=bootstrap_servers.split(","),
        value_serializer=lambda value: json.dumps(value, default=str).encode("utf-8"),
        key_serializer=lambda value: str(value).encode("utf-8") if value is not None else None,
        acks="all",
        retries=3,
        linger_ms=25,
    )


def emit_stream(dataset_dir, topic, bootstrap_servers, replay_speed=1.0, interval_ms=0, limit=0):
    if replay_speed < 0:
        raise ValueError("Replay speed must be zero (unpaced) or a positive multiplier")
    if interval_ms < 0:
        raise ValueError("Replay interval must not be negative")
    if limit < 0:
        raise ValueError("Record limit must not be negative")

    rows = load_rows(dataset_dir)
    first_row = next(rows, None)
    if first_row is None:
        print(f"No valid CSV records found in {dataset_dir}; skipping Kafka replay.")
        return

    supplier = build_producer(bootstrap_servers)
    first_ts = parse_timestamp(first_row["_timestamp"])
    last_timestamp = first_row["_timestamp"]
    start_real = time.monotonic()
    total = 0

    try:
        for index, row in enumerate(heapq.merge((first_row,), rows, key=lambda item: item["_timestamp"])):
            if limit and index >= limit:
                break
            if replay_speed > 0:
                event_time = parse_timestamp(row["_timestamp"])
                elapsed = (event_time - first_ts).total_seconds() * 1000 / replay_speed
                sleep_for = max(0.0, elapsed - ((time.monotonic() - start_real) * 1000))
                if sleep_for > 0:
                    time.sleep(sleep_for / 1000.0)

            payload = dict(row)
            payload["sequence"] = index
            payload["event_id"] = f"{row['source_file']}:{row['sequence']}"
            payload["data_source"] = "historical_replay"
            supplier.send(topic, key=payload["event_id"], value=payload)
            total += 1
            last_timestamp = row["_timestamp"]
            if interval_ms > 0:
                time.sleep(interval_ms / 1000.0)
            if total % 1000 == 0:
                supplier.flush()
            if total % 10000 == 0:
                print(f"Published {total} records to {topic}", flush=True)

        supplier.flush()
        print(
            f"Successfully replayed {total} rows to topic {topic} "
            f"between {first_ts.isoformat()} and {parse_timestamp(last_timestamp).isoformat()}"
        )
    finally:
        supplier.close()


def main():
    parser = argparse.ArgumentParser(description="Replay historical traffic CSV data into Kafka.")
    parser.add_argument("--bootstrap-servers", default=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"))
    parser.add_argument("--topic", default=os.getenv("KAFKA_TOPIC", "gavist5g_traffic"))
    parser.add_argument("--dataset-dir", default=os.getenv("DATASET_DIR", "/data"))
    parser.add_argument(
        "--replay-speed",
        type=float,
        default=float(os.getenv("REPLAY_SPEED", "0")),
        help="Event-time replay multiplier; 0 sends as fast as Kafka accepts events",
    )
    parser.add_argument("--interval-ms", type=float, default=float(os.getenv("REPLAY_INTERVAL_MS", "0")))
    parser.add_argument("--limit", type=int, default=0, help="Maximum number of records to publish; 0 means no limit")
    args = parser.parse_args()

    try:
        emit_stream(
            args.dataset_dir,
            args.topic,
            args.bootstrap_servers,
            replay_speed=args.replay_speed,
            interval_ms=args.interval_ms,
            limit=args.limit,
        )
    except Exception as exc:  # pragma: no cover
        print(f"Producer failed: {exc}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
