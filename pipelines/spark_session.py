import os

from pyspark.sql import SparkSession


def create_spark(app_name):
    builder = SparkSession.builder.appName(app_name).config("spark.sql.session.timeZone", "UTC")
    access_key = os.getenv("RUSTFS_ACCESS_KEY")
    secret_key = os.getenv("RUSTFS_SECRET_KEY")
    if access_key and secret_key:
        builder = builder.config("spark.hadoop.fs.s3a.access.key", access_key).config(
            "spark.hadoop.fs.s3a.secret.key", secret_key
        )
    return builder.getOrCreate()