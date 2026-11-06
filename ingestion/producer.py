#!/usr/bin/env python3
"""Replay normalized CSV traffic events to Kafka."""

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


TIMESTAMP_COLUMNS = ("timestamp", "event_time", "time", "datetime", "ts", "record_time", "eventtimestamp")
DATASET_CATEGORIES = {"video streaming", "online gaming"}
SERVICE_NAMES = ("PrimeVideo", "YouTube", "Netflix", "Crave", "LOL", "TFT", "VAL")
FLUSH_INTERVAL = 1_000
PROGRESS_INTERVAL = 10_000


def parse_timestamp(value):
    if value in (None, ""):
        raise ValueError("Empty timestamp")
    if isinstance(value, (int, float)):
        epoch = value / 1000 if value > 1_000_000_000_000 else value
        return datetime.fromtimestamp(epoch, timezone.utc)

    text = str(value).strip()
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        parsed = date_parser.parse(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=ZoneInfo(os.getenv("DATASET_TIMEZONE", "UTC")))
    return parsed.astimezone(timezone.utc)


def _dataset_parts(path, root):
    parts = path.parts
    for index, part in enumerate(parts[:-1]):
        if part.casefold() in {"global", "local"} and parts[index + 1].casefold() in DATASET_CATEGORIES:
            return parts[index:]
    return path.relative_to(root).parts


def _metadata(path, root):
    parts = _dataset_parts(path, root)
    scope = parts[0] if parts and parts[0].casefold() in {"global", "local"} else ""
    category_index = next(
        (i for i, part in enumerate(parts) if part.casefold() in DATASET_CATEGORIES),
        None,
    )
    category = parts[category_index] if category_index is not None else ""
    service = parts[category_index + 1] if category_index is not None and category_index + 2 < len(parts) else ""
    if not service:
        stem = re.sub(r"agg$", "", path.stem, flags=re.IGNORECASE)
        service = next((name for name in SERVICE_NAMES if stem.casefold().startswith(name.casefold())), stem)
    source_file = "/".join(parts)
    return scope, category, service, source_file


def _column(row, columns, name, fallback=None):
    value = row.get(columns.get(name.casefold(), ""))
    return fallback if value in (None, "") else value


def _csv_rows(path, root):
    scope, category, service, source_file = _metadata(path, root)
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames:
            return
        columns = {str(name).strip().casefold(): str(name).strip() for name in reader.fieldnames}
        timestamp_column = next((columns[name] for name in TIMESTAMP_COLUMNS if name in columns), None)
        previous_time = None

        for sequence, raw in enumerate(reader):
            row = {str(key).strip(): value.strip() if isinstance(value, str) else value
                   for key, value in raw.items() if key is not None}
            if raw.get(None):
                row["_extra_columns"] = raw[None]
            ingest_error, event_time = "", None
            timestamp = row.get(timestamp_column) if timestamp_column else None
            if not timestamp_column:
                ingest_error = "missing_timestamp_column"
            elif not timestamp:
                ingest_error = "missing_timestamp"
            else:
                try:
                    event_time = parse_timestamp(timestamp)
                except (OverflowError, TypeError, ValueError):
                    ingest_error = "invalid_timestamp"
            if event_time:
                if previous_time and event_time < previous_time:
                    raise ValueError(f"Timestamps are not sorted in {path} at row {sequence + 2}")
                previous_time = event_time

            event_time_text = event_time.isoformat() if event_time else ""
            row.update(
                {
                    "event_time": event_time_text,
                    "dataset_scope": scope,
                    "service_category": category,
                    "service_type": _column(row, columns, "service_type", service),
                    "traffic_volume": _column(row, columns, "traffic_volume", _column(row, columns, "length", "")),
                    "latency_ms": _column(row, columns, "latency_ms", _column(row, columns, "artt", "")),
                    "protocol": _column(row, columns, "protocol", ""),
                    "connection": _column(row, columns, "connection", ""),
                    "org": _column(row, columns, "org", ""),
                    "city": _column(row, columns, "city", ""),
                    "region": _column(row, columns, "region", ""),
                    "country": _column(row, columns, "country", ""),
                    "longitude": _column(row, columns, "longitude", ""),
                    "latitude": _column(row, columns, "latitude", ""),
                    "source_ip": _column(row, columns, "source_ip", _column(row, columns, "source", "")),
                    "destination_ip": _column(
                        row, columns, "destination_ip", _column(row, columns, "destination", "")
                    ),
                    "source_file": source_file,
                    "sequence": sequence,
                    "ingest_error": ingest_error,
                    "_sort_time": event_time or previous_time or datetime.min.replace(tzinfo=timezone.utc),
                }
            )
            yield row


def load_rows(dataset_dir):
    root = Path(dataset_dir).resolve()
    if root.is_file():
        if root.suffix.lower() != ".csv":
            raise ValueError(f"Expected a CSV file: {root}")
        files, dataset_root = [root], root.parent
    elif root.is_dir():
        files, dataset_root = sorted(root.rglob("*.csv")), root
    else:
        raise FileNotFoundError(f"Dataset path does not exist: {root}")
    return heapq.merge(*(_csv_rows(path, dataset_root) for path in files), key=lambda row: row["_sort_time"])


def build_producer(bootstrap_servers):
    return KafkaProducer(
        bootstrap_servers=[server.strip() for server in bootstrap_servers.split(",")],
        value_serializer=lambda value: json.dumps(value, default=str).encode(),
        key_serializer=lambda value: value.encode() if value else None,
        acks="all",
        retries=3,
        linger_ms=25,
    )


def _flush(producer, pending):
    producer.flush()
    for future in pending:
        if future is not None:
            future.get(timeout=60)
    sent = len(pending)
    pending.clear()
    return sent


def emit_stream(dataset_dir, topic, bootstrap_servers, replay_speed=0, interval_ms=0, limit=0):
    if replay_speed < 0 or interval_ms < 0 or limit < 0:
        raise ValueError("Replay speed, interval, and limit must not be negative")

    rows = load_rows(dataset_dir)
    first = next(rows, None)
    if first is None:
        print(f"No CSV rows found in {dataset_dir}")
        return

    producer, pending = build_producer(bootstrap_servers), []
    start_event, start_clock, sent, invalid_timestamps = None, None, 0, 0
    last_event = None
    try:
        for row in itertools.chain((first,), rows):
            if limit and sent + len(pending) >= limit:
                break
            event_time = parse_timestamp(row["event_time"]) if row["event_time"] else None
            if event_time:
                if start_event is None:
                    start_event, start_clock = event_time, time.monotonic()
                if replay_speed:
                    due = (event_time - start_event).total_seconds() / replay_speed
                    time.sleep(max(0, due - (time.monotonic() - start_clock)))
                last_event = event_time

            payload = {key: value for key, value in row.items() if key != "_sort_time"}
            payload["event_id"] = f"{row['source_file']}:{row['sequence']}"
            payload["data_source"] = "historical_replay"
            pending.append(producer.send(topic, key=payload["event_id"], value=payload))
            invalid_timestamps += bool(row["ingest_error"])
            if interval_ms:
                time.sleep(interval_ms / 1000)
            if len(pending) >= FLUSH_INTERVAL:
                sent += _flush(producer, pending)
                if sent % PROGRESS_INTERVAL == 0:
                    print(f"Kafka acknowledged {sent} records", flush=True)

        sent += _flush(producer, pending)
        time_range = f" ({start_event.isoformat()} to {last_event.isoformat()})" if start_event else ""
        print(f"Published {sent} acknowledged records to {topic}{time_range}; invalid timestamps={invalid_timestamps}")
    finally:
        producer.close()


def main():
    parser = argparse.ArgumentParser(description="Publish CSV traffic events to Kafka.")
    parser.add_argument("--bootstrap-servers", default=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"))
    parser.add_argument("--topic", default=os.getenv("KAFKA_TOPIC", "gavist5g_traffic"))
    parser.add_argument("--dataset-dir", default=os.getenv("DATASET_DIR", "/data"))
    parser.add_argument("--replay-speed", type=float, default=float(os.getenv("REPLAY_SPEED", "0")))
    parser.add_argument("--interval-ms", type=float, default=float(os.getenv("REPLAY_INTERVAL_MS", "0")))
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    try:
        emit_stream(
            args.dataset_dir,
            args.topic,
            args.bootstrap_servers,
            args.replay_speed,
            args.interval_ms,
            args.limit,
        )
    except Exception as error:
        print(f"Producer failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
