import os
import re


_TABLE_PATTERN = re.compile(r"([a-z][a-z0-9_]*)\.([a-z][a-z0-9_]*)\Z")
_SUFFIX_PATTERN = re.compile(r"[a-z0-9_]*\Z")


def _jdbc_options():
    return {
        "url": os.environ["DORIS_JDBC_URL"],
        "user": os.environ["DORIS_USER"],
        "password": os.environ["DORIS_PASSWORD"],
        "driver": "com.mysql.cj.jdbc.Driver",
        "batchsize": "1000",
        "numPartitions": "1",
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


def write_doris(frame, table, suffix=""):
    target = _resolve_table(frame, table, suffix)
    frame.coalesce(1).write.format("jdbc").options(**_jdbc_options()).option("dbtable", target).mode("append").save()
    return target


def read_doris(spark, table):
    if not _TABLE_PATTERN.fullmatch(table):
        raise ValueError(f"Invalid Doris table name: {table}")
    return spark.read.format("jdbc").options(**_jdbc_options()).option("dbtable", table).load()
