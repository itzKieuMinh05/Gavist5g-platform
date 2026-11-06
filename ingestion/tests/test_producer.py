import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ingestion import producer


CSV_COLUMNS = [
    "Time",
    "Source",
    "Destination",
    "Protocol",
    "Country",
    "Region",
    "City",
    "Org",
    "Longitude",
    "Latitude",
    "Connection",
    "Length",
    "ARTT",
]


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def make_row(timestamp, protocol="TCP"):
    return {
        "Time": timestamp,
        "Source": "192.168.65.91",
        "Destination": "216.58.209.202",
        "Protocol": protocol,
        "Country": "FI",
        "Region": "Pirkanmaa",
        "City": "Tampere",
        "Org": "Elisa",
        "Longitude": "61.4946",
        "Latitude": "23.7744",
        "Connection": "5GHotspot",
        "Length": "1366",
        "ARTT": "10",
    }


class FakeProducer:
    def __init__(self):
        self.records = []
        self.closed = False

    def send(self, topic, key, value):
        self.records.append((topic, key, value))
        return FakeFuture()

    def flush(self):
        pass

    def close(self):
        self.closed = True


class FakeFuture:
    def get(self, timeout):
        return None


class ProducerTests(unittest.TestCase):
    def test_load_rows_normalizes_dataset_fields_and_merges_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            video = root / "Global" / "Video Streaming" / "YouTubeTampereAgg.csv"
            gaming = root / "Global" / "Online Gaming" / "LOL" / "LOL1LondonAgg.csv"
            write_csv(video, [make_row("2024-08-18 12:40:08", "UDP")])
            write_csv(gaming, [make_row("2024-08-18 12:40:07")])

            rows = list(producer.load_rows(root))

        self.assertEqual([row["service_type"] for row in rows], ["LOL", "YouTube"])
        youtube = rows[1]
        self.assertEqual(youtube["event_time"], "2024-08-18T12:40:08+00:00")
        self.assertEqual(youtube["traffic_volume"], "1366")
        self.assertEqual(youtube["latency_ms"], "10")
        self.assertEqual(youtube["protocol"], "UDP")
        self.assertEqual(youtube["connection"], "5GHotspot")
        self.assertEqual(youtube["org"], "Elisa")
        self.assertEqual(youtube["source_ip"], "192.168.65.91")
        self.assertEqual(youtube["Destination"], "216.58.209.202")

    def test_fast_replay_preserves_timestamp_and_limit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            csv_path = root / "Global" / "Video Streaming" / "YouTubeTampereAgg.csv"
            write_csv(
                csv_path,
                [
                    make_row("2024-08-18 12:40:08"),
                    make_row("2024-08-18 12:40:09"),
                ],
            )
            fake = FakeProducer()
            with patch.object(producer, "build_producer", return_value=fake), patch.object(
                producer.time, "sleep"
            ) as sleep:
                producer.emit_stream(root, "test-topic", "kafka:9092", replay_speed=0, limit=1)

        self.assertEqual(len(fake.records), 1)
        self.assertEqual(fake.records[0][0], "test-topic")
        self.assertEqual(fake.records[0][1], "Global/Video Streaming/YouTubeTampereAgg.csv:0")
        self.assertEqual(fake.records[0][2]["event_time"], "2024-08-18T12:40:08+00:00")
        self.assertEqual(fake.records[0][2]["event_id"], fake.records[0][1])
        self.assertEqual(fake.records[0][2]["sequence"], 0)
        self.assertTrue(fake.closed)
        sleep.assert_not_called()

    def test_single_file_replay_keeps_stable_identity_and_dataset_dimensions(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            csv_path = root / "Global" / "Online Gaming" / "LOL" / "LOL8Agg.csv"
            write_csv(csv_path, [make_row("not-a-timestamp")])

            from_directory = list(producer.load_rows(root))
            from_file = list(producer.load_rows(csv_path))

        self.assertEqual(from_directory[0]["source_file"], from_file[0]["source_file"])
        self.assertEqual(from_file[0]["source_file"], "Global/Online Gaming/LOL/LOL8Agg.csv")
        self.assertEqual(from_file[0]["dataset_scope"], "Global")
        self.assertEqual(from_file[0]["service_category"], "Online Gaming")
        self.assertEqual(from_file[0]["service_type"], "LOL")
        self.assertEqual(from_file[0]["ingest_error"], "invalid_timestamp")
        self.assertEqual(from_file[0]["event_time"], "")


if __name__ == "__main__":
    unittest.main()
