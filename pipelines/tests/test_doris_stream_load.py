import base64
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from doris_sink import _write_stream_load, write_doris


class DorisStreamLoadTests(unittest.TestCase):
    def send(self, payloads, results, batch_rows="2"):
        frame = Mock()
        frame.columns = ["event_id", "event_time"]
        frame.coalesce.return_value.select.return_value.foreachPartition.side_effect = (
            lambda send_partition: send_partition(iter((payload,) for payload in payloads))
        )
        opener = Mock()
        opener.open.side_effect = [io.BytesIO(json.dumps(result).encode()) for result in results]
        with patch.dict(os.environ, {
            "DORIS_STREAM_LOAD_ENDPOINT": "http://doris-be:8040",
            "DORIS_USER": "test",
            "DORIS_PASSWORD": "test-password",
            "DORIS_STREAM_LOAD_BATCH_ROWS": batch_rows,
        }), patch("pyspark.sql.functions.struct"), patch("pyspark.sql.functions.to_json") as serialize, patch(
            "urllib.request.build_opener", return_value=opener
        ):
            _write_stream_load(frame, "warehouse.traffic_event_fact", 2)
        return frame, opener, serialize

    @staticmethod
    def success(rows):
        return {"Status": "Success", "NumberLoadedRows": rows, "NumberFilteredRows": 0, "NumberUnselectedRows": 0}

    def test_batches_exact_rows_and_preserves_json(self):
        payloads = [json.dumps({"event_id": value}, ensure_ascii=False) for value in ["Việt Nam", "b", "c"]]
        frame, opener, serialize = self.send(payloads, [self.success(2), self.success(1)])
        self.assertEqual(opener.open.call_count, 2)
        requests = [call.args[0] for call in opener.open.call_args_list]
        self.assertEqual(requests[0].data.decode().splitlines(), payloads[:2])
        self.assertEqual(requests[1].data.decode().splitlines(), payloads[2:])
        self.assertNotEqual(requests[0].get_header("Label"), requests[1].get_header("Label"))
        headers = {key.lower(): value for key, value in requests[0].header_items()}
        self.assertEqual(headers["authorization"], "Basic " + base64.b64encode(b"test:test-password").decode())
        self.assertEqual(headers["strict_mode"], "true")
        self.assertEqual(headers["max_filter_ratio"], "0")
        self.assertEqual(headers["timezone"], "UTC")
        self.assertEqual(requests[0].method, "PUT")
        self.assertEqual(requests[0].full_url, "http://doris-be:8040/api/warehouse/traffic_event_fact/_stream_load")
        self.assertEqual(serialize.call_args.args[1]["timestampFormat"], "yyyy-MM-dd HH:mm:ss")
        self.assertEqual(serialize.call_args.args[1]["ignoreNullFields"], "false")
        frame.coalesce.assert_called_once_with(2)

    def test_failure_filtered_rows_partial_load_and_visibility_timeout_abort(self):
        failures = [
            {**self.success(1), "Status": "Fail"},
            {**self.success(1), "Status": "Publish Timeout"},
            {**self.success(1), "NumberFilteredRows": 1},
            {**self.success(1), "NumberUnselectedRows": 1},
            self.success(0),
            {"Status": "Success"},
        ]
        for response in failures:
            with self.subTest(response=response), self.assertRaises(RuntimeError):
                self.send(['{"event_id":"a"}'], [response])

    def test_empty_partition_does_not_open_a_request(self):
        _, opener, _ = self.send([], [])
        opener.open.assert_not_called()

    def test_invalid_batch_size_is_rejected(self):
        with self.assertRaises(ValueError):
            self.send([], [], batch_rows="0")

    def test_write_mode_is_opt_in(self):
        frame = Mock()
        with patch.dict(os.environ, {"DORIS_WRITE_MODE": "stream_load"}), patch(
            "doris_sink._resolve_table", return_value="warehouse.traffic_event_fact"
        ), patch("doris_sink._write_stream_load") as stream:
            self.assertEqual(write_doris(frame, "warehouse.traffic_event_fact", num_partitions=2), "warehouse.traffic_event_fact")
        stream.assert_called_once_with(frame, "warehouse.traffic_event_fact", 2)

    def test_default_mode_preserves_jdbc_options(self):
        frame = Mock()
        with patch.dict(os.environ, {
            "DORIS_WRITE_MODE": "jdbc",
            "DORIS_JDBC_URL": "jdbc:mysql://doris-fe:9030/warehouse",
            "DORIS_USER": "test",
            "DORIS_PASSWORD": "test-password",
        }), patch("doris_sink._resolve_table", return_value="warehouse.traffic_event_fact"), patch(
            "doris_sink._write_stream_load"
        ) as stream:
            write_doris(frame, "warehouse.traffic_event_fact", num_partitions=2, batch_size=1000)
        frame.coalesce.assert_called_once_with(2)
        options = frame.coalesce.return_value.write.format.return_value.options.call_args.kwargs
        self.assertEqual(options["numPartitions"], "2")
        self.assertEqual(options["batchsize"], "1000")
        stream.assert_not_called()


if __name__ == "__main__":
    unittest.main()
