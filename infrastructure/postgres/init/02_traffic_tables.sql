CREATE SCHEMA IF NOT EXISTS hot;

CREATE TABLE IF NOT EXISTS hot.traffic_minute_agg (
    window_start TIMESTAMPTZ NOT NULL,
    window_end TIMESTAMPTZ NOT NULL,
    dataset_scope VARCHAR(16) NOT NULL,
    service_category VARCHAR(64) NOT NULL,
    service_type VARCHAR(64) NOT NULL,
    country VARCHAR(64) NOT NULL,
    region VARCHAR(128) NOT NULL,
    city VARCHAR(128) NOT NULL,
    protocol VARCHAR(32) NOT NULL,
    connection VARCHAR(64) NOT NULL,
    org VARCHAR(256) NOT NULL,
    traffic_bytes DOUBLE PRECISION,
    avg_rtt_ms DOUBLE PRECISION,
    event_count BIGINT NOT NULL,
    CONSTRAINT pk_traffic_minute_agg PRIMARY KEY (
        window_start,
        dataset_scope,
        service_category,
        service_type,
        country,
        region,
        city,
        protocol,
        connection,
        org
    )
);

CREATE INDEX IF NOT EXISTS ix_traffic_minute_agg_event
    ON hot.traffic_minute_agg (window_start, dataset_scope, service_category, service_type);
