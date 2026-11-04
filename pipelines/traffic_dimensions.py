from pyspark.sql import DataFrame
from pyspark.sql.functions import col, lit, lower, trim, when


TRAFFIC_DIMENSIONS = [
    "dataset_scope",
    "service_category",
    "service_type",
    "country",
    "region",
    "city",
    "protocol",
    "connection",
    "org",
]


def normalize_traffic_dimensions(events: DataFrame) -> DataFrame:
    for dimension in TRAFFIC_DIMENSIONS:
        events = events.withColumn(
            dimension,
            when(
                col(dimension).isNull() | (trim(col(dimension)) == ""),
                lit("Unknown"),
            ).otherwise(col(dimension)),
        )
    return events


def filter_official_dataset_events(events: DataFrame) -> DataFrame:
    return events.filter(
        lower(col("dataset_scope")).isin("global", "local")
        & lower(col("service_category")).isin("video streaming", "online gaming")
    )
