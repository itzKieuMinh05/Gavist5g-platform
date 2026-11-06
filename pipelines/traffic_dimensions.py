"""Canonical dimensions and dimension-level cleanup for traffic events."""

from pyspark.sql import Column, DataFrame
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


def normalize_traffic_dimensions(events: DataFrame, unknown_value: str = "Unknown") -> DataFrame:
    """Replace missing dimension values with a single, queryable placeholder."""
    missing_columns = set(TRAFFIC_DIMENSIONS).difference(events.columns)
    if missing_columns:
        raise ValueError(f"Traffic events are missing dimensions: {sorted(missing_columns)}")
    for dimension in TRAFFIC_DIMENSIONS:
        events = events.withColumn(
            dimension,
            when(
                col(dimension).isNull() | (trim(col(dimension)) == ""),
                lit(unknown_value),
            ).otherwise(col(dimension)),
        )
    return events


def official_dataset_condition() -> Column:
    """Return the condition identifying the project-owned source datasets."""
    return (
        lower(trim(col("dataset_scope"))).isin("global", "local")
        & lower(trim(col("service_category"))).isin("video streaming", "online gaming")
    )
