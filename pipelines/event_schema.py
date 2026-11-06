from pyspark.sql.types import LongType, StringType, StructField, StructType


EVENT_SCHEMA = StructType(
    [
        StructField("timestamp", StringType()),
        StructField("Time", StringType()),
        StructField("event_time", StringType()),
        StructField("_timestamp", StringType()),
        StructField("dataset_scope", StringType()),
        StructField("service_category", StringType()),
        StructField("service_type", StringType()),
        StructField("city", StringType()),
        StructField("region", StringType()),
        StructField("country", StringType()),
        StructField("protocol", StringType()),
        StructField("connection", StringType()),
        StructField("org", StringType()),
        StructField("longitude", StringType()),
        StructField("latitude", StringType()),
        StructField("source_ip", StringType()),
        StructField("destination_ip", StringType()),
        StructField("traffic_volume", StringType()),
        StructField("latency_ms", StringType()),
        StructField("sequence", LongType()),
        StructField("source_file", StringType()),
        StructField("ingest_error", StringType()),
    ]
)