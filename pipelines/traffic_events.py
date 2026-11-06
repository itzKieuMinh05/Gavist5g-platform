from pyspark.sql import DataFrame
from pyspark.sql.functions import (
    avg,
    coalesce,
    col,
    concat_ws,
    count,
    from_json,
    isnan,
    lit,
    sum as sum_value,
    try_to_timestamp,
    trim,
    when,
    window,
)

from event_schema import EVENT_SCHEMA
from traffic_dimensions import (
    TRAFFIC_DIMENSIONS,
    normalize_traffic_dimensions,
    official_dataset_condition,
)


def _valid_condition(events: DataFrame, require_event_id: bool):
    valid = (
        col("_event_json_valid")
        & col("event_time").isNotNull()
        & col("traffic_volume").isNotNull()
        & ~isnan(col("traffic_volume"))
        & (col("traffic_volume") >= 0)
        & (col("traffic_volume") != float("inf"))
        & (col("traffic_volume") != float("-inf"))
        & (
            col("_latency_raw").isNull()
            | (trim(col("_latency_raw")) == "")
            | (
                col("latency_ms").isNotNull()
                & ~isnan(col("latency_ms"))
                & (col("latency_ms") != float("inf"))
                & (col("latency_ms") != float("-inf"))
            )
        )
        & col("service_type").isNotNull()
        & (trim(col("service_type")) != "")
        & ~col("service_type").eqNullSafe("Unknown")
        & (col("ingest_error").isNull() | col("ingest_error").eqNullSafe(""))
        & official_dataset_condition()
    )
    if "record_status" in events.columns:
        valid = valid & (col("record_status").isNull() | col("record_status").eqNullSafe("valid"))
    if require_event_id:
        valid = valid & col("event_id").isNotNull() & (trim(col("event_id")) != "")
    return valid


def parse_event_payload(events: DataFrame, payload_column: str = "raw_json") -> DataFrame:
    parsed = events.withColumn("_event", from_json(col(payload_column), EVENT_SCHEMA))
    payload_fields = [field.name for field in EVENT_SCHEMA.fields if field.name in parsed.columns]
    return (
        parsed.drop(*payload_fields)
        .select("*", col("_event").isNotNull().alias("_event_json_valid"), "_event.*")
        .drop("_event")
        .withColumn(
            "event_time",
            coalesce(
                try_to_timestamp(col("event_time")),
                try_to_timestamp(col("timestamp")),
                try_to_timestamp(col("Time")),
                try_to_timestamp(col("_timestamp")),
            ),
        )
        .withColumn("_latency_raw", col("latency_ms"))
        .withColumn("traffic_volume", col("traffic_volume").cast("double"))
        .withColumn("latency_ms", col("latency_ms").cast("double"))
    )


def valid_traffic_events(events: DataFrame, require_event_id: bool = False) -> DataFrame:
    events = normalize_traffic_dimensions(events)
    return events.filter(_valid_condition(events, require_event_id))


def quarantine_traffic_events(events: DataFrame) -> DataFrame:
    events = normalize_traffic_dimensions(events)
    if "record_status" not in events.columns:
        events = events.withColumn("record_status", lit("valid"))
    if "reject_reason" not in events.columns:
        events = events.withColumn("reject_reason", lit(""))
    invalid = events.filter(~_valid_condition(events, require_event_id=True))

    reasons = [
        when(~col("_event_json_valid"), lit("invalid_json")),
        when(col("event_id").isNull() | (trim(col("event_id")) == ""), lit("missing_event_id")),
        when(col("event_time").isNull(), lit("invalid_event_time")),
        when(col("traffic_volume").isNull() | isnan(col("traffic_volume")), lit("invalid_traffic_volume")),
        when(
            (col("traffic_volume") == float("inf")) | (col("traffic_volume") == float("-inf")),
            lit("invalid_traffic_volume"),
        ),
        when(col("traffic_volume") < 0, lit("negative_traffic_volume")),
        when(
            col("_latency_raw").isNotNull()
            & (trim(col("_latency_raw")) != "")
            & (
                col("latency_ms").isNull()
                | isnan(col("latency_ms"))
                | (col("latency_ms") == float("inf"))
                | (col("latency_ms") == float("-inf"))
            ),
            lit("invalid_latency"),
        ),
        when(
            col("service_type").isNull()
            | (trim(col("service_type")) == "")
            | col("service_type").eqNullSafe("Unknown"),
            lit("missing_service_type"),
        ),
        when(~official_dataset_condition(), lit("invalid_official_dimensions")),
        when(col("ingest_error").isNotNull() & (trim(col("ingest_error")) != ""), col("ingest_error")),
        when(
            col("record_status").eqNullSafe("quarantine"),
            when(
                col("reject_reason").isNull() | (trim(col("reject_reason")) == ""),
                lit("previously_quarantined"),
            ).otherwise(col("reject_reason")),
        ),
    ]
    return invalid.withColumn(
        "reject_reason",
        when(
            col("reject_reason").isNotNull() & (trim(col("reject_reason")) != ""),
            col("reject_reason"),
        ).otherwise(
            when(concat_ws(";", *reasons) == "", lit("invalid_event")).otherwise(concat_ws(";", *reasons))
        ),
    ).withColumn("record_status", lit("quarantine"))


def build_window_aggregates(events: DataFrame, duration: str) -> DataFrame:
    return (
        events.groupBy(window("event_time", duration), *TRAFFIC_DIMENSIONS)
        .agg(
            sum_value("traffic_volume").alias("traffic_bytes"),
            avg("latency_ms").alias("avg_rtt_ms"),
            count("*").alias("event_count"),
        )
        .select(
            col("window.start").alias("window_start"),
            col("window.end").alias("window_end"),
            *TRAFFIC_DIMENSIONS,
            "traffic_bytes",
            "avg_rtt_ms",
            "event_count",
        )
    )
