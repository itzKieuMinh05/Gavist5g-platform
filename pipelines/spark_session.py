"""Spark session factory shared by every pipeline entry point."""

import os

from pyspark.sql import SparkSession


SPARK_TIMEZONE = "UTC"


def create_spark(app_name: str) -> SparkSession:
    """Create a UTC Spark session with optional RustFS credentials."""
    if not app_name.strip():
        raise ValueError("Spark application name must not be empty")

    builder = SparkSession.builder.appName(app_name).config("spark.sql.session.timeZone", SPARK_TIMEZONE)
    access_key = os.getenv("RUSTFS_ACCESS_KEY")
    secret_key = os.getenv("RUSTFS_SECRET_KEY")
    if access_key and secret_key:
        builder = builder.config("spark.hadoop.fs.s3a.access.key", access_key).config(
            "spark.hadoop.fs.s3a.secret.key", secret_key
        )
    return builder.getOrCreate()
