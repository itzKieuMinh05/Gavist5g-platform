import json
import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from pyspark.sql import SparkSession

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cold.batch_to_warehouse import _chunks, _validated_events
from cold.raw_stream import classify_raw_events
from doris_sink import write_doris
from traffic_events import parse_event_payload, quarantine_traffic_events, valid_traffic_events


def event_payload(**overrides):
    event = {
        "event_time": "2024-08-18T12:40:08+00:00",
        "dataset_scope": "Global",
        "service_category": "Online Gaming",
        "service_type": "LOL",
        "traffic_volume": "1366",
        "latency_ms": "10",
        "country": "FI",
        "region": "Pirkanmaa",
        "city": "Tampere",
        "protocol": "TCP",
        "connection": "5GHotspot",
        "org": "Elisa",
        "ingest_error": "",
    }
    return json.dumps({**event, **overrides})


class TrafficEventTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spark = (
            SparkSession.builder.master("local[1]")
            .appName("traffic-event-tests")
            .config("spark.ui.enabled", "false")
            .getOrCreate()
        )
        cls.spark.sparkContext.setLogLevel("ERROR")

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def test_valid_and_quarantine_classification(self):
        source = self.spark.createDataFrame(
            [
                {
                    "raw_json": event_payload(),
                    "event_id": "traffic.csv:0",
                    "record_status": "valid",
                    "reject_reason": "",
                },
                {
                    "raw_json": event_payload(event_time="invalid"),
                    "event_id": "traffic.csv:1",
                    "record_status": "quarantine",
                    "reject_reason": "invalid_event_time",
                },
                {
                    "raw_json": "{invalid",
                    "event_id": "traffic.csv:2",
                    "record_status": "quarantine",
                    "reject_reason": "invalid_json",
                },
            ]
        )
        events = parse_event_payload(source)
        valid = valid_traffic_events(events, require_event_id=True)
        rejected = quarantine_traffic_events(events)

        self.assertEqual(valid.count(), 1)
        self.assertEqual(
            {row.reject_reason for row in rejected.select("reject_reason").collect()},
            {"invalid_event_time", "invalid_json"},
        )

    def test_batch_deduplicates_ids_and_quarantines_missing_ids(self):
        source = self.spark.createDataFrame(
            [
                {"raw_json": event_payload(), "event_id": "traffic.csv:0"},
                {"raw_json": event_payload(), "event_id": "traffic.csv:0"},
                {"raw_json": event_payload(), "event_id": None},
            ]
        )
        valid, rejected = _validated_events(source)

        self.assertEqual(valid.count(), 1)
        self.assertEqual(rejected.count(), 1)
        self.assertEqual(rejected.first().reject_reason, "missing_event_id")

    def test_batch_chunks_raw_files_with_a_bounded_size(self):
        self.assertEqual(
            list(_chunks(["a", "b", "c", "d", "e"], 2)),
            [["a", "b"], ["c", "d"], ["e"]],
        )

    def test_doris_sink_uses_requested_jdbc_parallelism(self):
        frame = Mock()
        with patch("doris_sink._resolve_table", return_value="gavist5g_warehouse.traffic_event_fact"):
            with patch.dict(
                os.environ,
                {
                    "DORIS_JDBC_URL": "jdbc:mysql://doris-fe:9030/gavist5g_warehouse",
                    "DORIS_USER": "root",
                    "DORIS_PASSWORD": "",
                },
            ):
                target = write_doris(
                    frame,
                    "gavist5g_warehouse.traffic_event_fact",
                    num_partitions=2,
                    batch_size=1000,
                )

        frame.coalesce.assert_called_once_with(2)
        options = frame.coalesce.return_value.write.format.return_value.options
        self.assertEqual(options.call_args.kwargs["numPartitions"], "2")
        self.assertEqual(options.call_args.kwargs["batchsize"], "1000")
        self.assertEqual(target, "gavist5g_warehouse.traffic_event_fact")

    def test_raw_classification_retains_payload_and_kafka_lineage(self):
        source = self.spark.createDataFrame(
            [
                {
                    "raw_json": event_payload(),
                    "event_id": "traffic.csv:0",
                    "kafka_topic": "traffic",
                    "kafka_partition": 0,
                    "kafka_offset": 1,
                    "kafka_timestamp": datetime(2024, 8, 18, tzinfo=timezone.utc),
                },
                {
                    "raw_json": "{invalid",
                    "event_id": "traffic.csv:1",
                    "kafka_topic": "traffic",
                    "kafka_partition": 0,
                    "kafka_offset": 2,
                    "kafka_timestamp": datetime(2024, 8, 18, tzinfo=timezone.utc),
                },
            ]
        )
        rows = classify_raw_events(source).collect()

        self.assertEqual(len(rows), 2)
        self.assertEqual({row.record_status for row in rows}, {"valid", "quarantine"})
        self.assertEqual({row.event_date for row in rows}, {"2024-08-18"})
        self.assertEqual({row.kafka_offset for row in rows}, {1, 2})
        self.assertIn(event_payload(), {row.raw_json for row in rows})
        self.assertIn("{invalid", {row.raw_json for row in rows})


if __name__ == "__main__":
    unittest.main()
