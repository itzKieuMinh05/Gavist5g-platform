import itertools
import os
import re

import psycopg2
from psycopg2.extras import execute_values


_IDENTIFIER = re.compile(r"[a-z][a-z0-9_]*\Z")


def _validate_identifiers(table, columns, key_columns):
    parts = table.split(".")
    if len(parts) != 2 or any(not _IDENTIFIER.fullmatch(part) for part in parts):
        raise ValueError(f"Invalid PostgreSQL table name: {table}")
    if not columns or any(not _IDENTIFIER.fullmatch(column) for column in columns):
        raise ValueError(f"Invalid PostgreSQL columns: {columns}")
    if not key_columns or any(column not in columns for column in key_columns):
        raise ValueError(f"Invalid PostgreSQL conflict key: {key_columns}")


def write_upserts(frame, table, columns, key_columns):
    _validate_identifiers(table, columns, key_columns)
    updates = [column for column in columns if column not in key_columns]
    if not updates:
        raise ValueError("PostgreSQL upsert requires at least one non-key column")

    column_sql = ", ".join(columns)
    key_sql = ", ".join(key_columns)
    update_sql = ", ".join(f"{column} = EXCLUDED.{column}" for column in updates)
    statement = (
        f"INSERT INTO {table} ({column_sql}) VALUES %s "
        f"ON CONFLICT ({key_sql}) DO UPDATE SET {update_sql}"
    )
    connection = psycopg2.connect(
        host=os.environ["POSTGRES_HOST"],
        port=os.environ.get("POSTGRES_PORT", "5432"),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )
    try:
        with connection.cursor() as cursor:
            row_iterator = (
                tuple(row[column] for column in columns)
                for row in frame.select(*columns).toLocalIterator()
            )
            while rows := list(itertools.islice(row_iterator, 1000)):
                execute_values(cursor, statement, rows, page_size=1000)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
