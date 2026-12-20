import os
import re


_TABLE_PATTERN = re.compile(r"([a-z][a-z0-9_]*)\.([a-z][a-z0-9_]*)\Z")
_SUFFIX_PATTERN = re.compile(r"[a-z0-9_]*\Z")


def _jdbc_options(num_partitions=1, batch_size=200):
    return {
        "url": os.environ["DORIS_JDBC_URL"],
        "user": os.environ["DORIS_USER"],
        "password": os.environ["DORIS_PASSWORD"],
        "driver": "com.mysql.cj.jdbc.Driver",
        "batchsize": str(batch_size),
        "numPartitions": str(num_partitions),
    }


def _resolve_table(frame, table, suffix):
    match = _TABLE_PATTERN.fullmatch(table)
    if not match:
        raise ValueError(f"Invalid Doris table name: {table}")
    if not _SUFFIX_PATTERN.fullmatch(suffix):
        raise ValueError("Doris table suffix may contain only lowercase letters, digits, and underscores")
    database, base_name = match.groups()
    target = f"{database}.{base_name}{suffix}"
    if suffix:
        connection = frame.sparkSession._jvm.java.sql.DriverManager.getConnection(
            os.environ["DORIS_JDBC_URL"],
            os.environ["DORIS_USER"],
            os.environ["DORIS_PASSWORD"],
        )
        try:
            statement = connection.createStatement()
            try:
                statement.execute(f"CREATE TABLE IF NOT EXISTS {target} LIKE {database}.{base_name}")
            finally:
                statement.close()
        finally:
            connection.close()
    return target


def write_doris(frame, table, suffix="", num_partitions=1, batch_size=200):
    if num_partitions < 1:
        raise ValueError("Doris JDBC writes require at least one partition")
    if batch_size < 1:
        raise ValueError("Doris JDBC writes require a batch size of at least one")
    target = _resolve_table(frame, table, suffix)
    write_mode = os.getenv("DORIS_WRITE_MODE", "jdbc")
    if write_mode == "stream_load":
        _write_stream_load(frame, target, num_partitions)
        return target
    if write_mode != "jdbc":
        raise ValueError(f"Unsupported Doris write mode: {write_mode}")
    (
        frame.coalesce(num_partitions)
        .write.format("jdbc")
        .options(**_jdbc_options(num_partitions, batch_size))
        .option("dbtable", target)
        .mode("append")
        .save()
    )
    return target


def _write_stream_load(frame, target, num_partitions):
    from pyspark.sql.functions import struct, to_json

    endpoint = os.environ["DORIS_STREAM_LOAD_ENDPOINT"].rstrip("/")
    database, table = target.split(".")
    url = f"{endpoint}/api/{database}/{table}/_stream_load"
    user, password = os.environ["DORIS_USER"], os.environ["DORIS_PASSWORD"]
    columns = ",".join(frame.columns)
    batch_rows = int(os.getenv("DORIS_STREAM_LOAD_BATCH_ROWS", "25000"))
    if batch_rows < 1:
        raise ValueError("Doris Stream Load batch rows must be positive")

    # Serialize dates in the same UTC SQL format used by the JDBC sink.
    payloads = frame.coalesce(num_partitions).select(
        to_json(
            struct(*frame.columns),
            {"timestampFormat": "yyyy-MM-dd HH:mm:ss", "dateFormat": "yyyy-MM-dd", "ignoreNullFields": "false"},
        )
    )

    def send_partition(rows):
        import base64
        import itertools
        import json
        import urllib.request
        import uuid

        authorization = base64.b64encode(f"{user}:{password}".encode()).decode()
        # A direct BE endpoint avoids redirecting authenticated PUT requests.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        while True:
            batch = list(itertools.islice(rows, batch_rows))
            if not batch:
                return
            request = urllib.request.Request(
                url,
                data=("\n".join(row[0] for row in batch) + "\n").encode("utf-8"),
                method="PUT",
                headers={
                    "Authorization": f"Basic {authorization}",
                    "Content-Type": "application/json",
                    "label": f"cold_{uuid.uuid4().hex}",
                    "format": "json",
                    "read_json_by_line": "true",
                    "columns": columns,
                    "strict_mode": "true",
                    "max_filter_ratio": "0",
                    "timeout": "300",
                    "timezone": "UTC",
                },
            )
            with opener.open(request, timeout=330) as response:
                result = json.load(response)
            # Aggregates may read only after all fact rows are visible. A publish
            # timeout leaves manifests uncommitted, so Unique Key upserts can retry.
            if (
                result.get("Status") != "Success"
                or int(result.get("NumberLoadedRows", -1)) != len(batch)
                or int(result.get("NumberFilteredRows", -1)) != 0
                or int(result.get("NumberUnselectedRows", -1)) != 0
            ):
                raise RuntimeError(f"Doris Stream Load did not publish every row: {result}")
            print(f"Stream loaded {len(batch)} rows into {target}", flush=True)

    payloads.foreachPartition(send_partition)


def read_doris(spark, table):
    if not _TABLE_PATTERN.fullmatch(table):
        raise ValueError(f"Invalid Doris table name: {table}")
    return spark.read.format("jdbc").options(**_jdbc_options()).option("dbtable", table).load()
