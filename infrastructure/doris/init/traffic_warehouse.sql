CREATE DATABASE IF NOT EXISTS gavist5g_warehouse;

CREATE TABLE IF NOT EXISTS gavist5g_warehouse.traffic_event_fact (
    event_id VARCHAR(512) NOT NULL,
    event_time DATETIME NOT NULL,
    event_date DATE NOT NULL,
    hour_bucket INT NOT NULL,
    dataset_scope VARCHAR(16) NOT NULL,
    service_category VARCHAR(64) NOT NULL,
    service_type VARCHAR(64) NOT NULL,
    country VARCHAR(64) NOT NULL,
    region VARCHAR(128) NOT NULL,
    city VARCHAR(128) NOT NULL,
    protocol VARCHAR(32) NOT NULL,
    connection VARCHAR(64) NOT NULL,
    org VARCHAR(256) NOT NULL,
    traffic_bytes DOUBLE NOT NULL,
    latency_ms DOUBLE,
    kafka_topic VARCHAR(128),
    kafka_partition INT,
    kafka_offset BIGINT,
    kafka_timestamp DATETIME
)
UNIQUE KEY(event_id)
DISTRIBUTED BY HASH(event_id) BUCKETS 4
PROPERTIES (
    "replication_num" = "1",
    "enable_unique_key_merge_on_write" = "true"
);

CREATE TABLE IF NOT EXISTS gavist5g_warehouse.traffic_hourly (
    event_date DATE NOT NULL,
    hour_bucket INT NOT NULL,
    dataset_scope VARCHAR(16) NOT NULL,
    service_category VARCHAR(64) NOT NULL,
    service_type VARCHAR(64) NOT NULL,
    country VARCHAR(64) NOT NULL,
    region VARCHAR(128) NOT NULL,
    city VARCHAR(128) NOT NULL,
    protocol VARCHAR(32) NOT NULL,
    connection VARCHAR(64) NOT NULL,
    org VARCHAR(256) NOT NULL,
    traffic_bytes DOUBLE,
    avg_rtt_ms DOUBLE,
    peak_rtt_ms DOUBLE,
    event_count BIGINT NOT NULL
)
UNIQUE KEY(event_date, hour_bucket, dataset_scope, service_category, service_type, country, region, city, protocol, connection, org)
PARTITION BY RANGE(event_date) (
    PARTITION p202405 VALUES [('2024-05-01'), ('2024-06-01')),
    PARTITION p202406 VALUES [('2024-06-01'), ('2024-07-01')),
    PARTITION p202407 VALUES [('2024-07-01'), ('2024-08-01')),
    PARTITION p202408 VALUES [('2024-08-01'), ('2024-09-01')),
    PARTITION p202409 VALUES [('2024-09-01'), ('2024-10-01'))
)
DISTRIBUTED BY HASH(dataset_scope, service_type) BUCKETS 4
PROPERTIES (
    "replication_num" = "1",
    "enable_unique_key_merge_on_write" = "true",
    "dynamic_partition.enable" = "true",
    "dynamic_partition.time_unit" = "MONTH",
    "dynamic_partition.start" = "-240",
    "dynamic_partition.end" = "3",
    "dynamic_partition.prefix" = "p",
    "dynamic_partition.buckets" = "4"
);

CREATE TABLE IF NOT EXISTS gavist5g_warehouse.traffic_daily (
    event_date DATE NOT NULL,
    dataset_scope VARCHAR(16) NOT NULL,
    service_category VARCHAR(64) NOT NULL,
    service_type VARCHAR(64) NOT NULL,
    country VARCHAR(64) NOT NULL,
    region VARCHAR(128) NOT NULL,
    city VARCHAR(128) NOT NULL,
    protocol VARCHAR(32) NOT NULL,
    connection VARCHAR(64) NOT NULL,
    org VARCHAR(256) NOT NULL,
    traffic_bytes DOUBLE,
    avg_rtt_ms DOUBLE,
    peak_rtt_ms DOUBLE,
    event_count BIGINT NOT NULL
)
UNIQUE KEY(event_date, dataset_scope, service_category, service_type, country, region, city, protocol, connection, org)
PARTITION BY RANGE(event_date) (
    PARTITION p202405 VALUES [('2024-05-01'), ('2024-06-01')),
    PARTITION p202406 VALUES [('2024-06-01'), ('2024-07-01')),
    PARTITION p202407 VALUES [('2024-07-01'), ('2024-08-01')),
    PARTITION p202408 VALUES [('2024-08-01'), ('2024-09-01')),
    PARTITION p202409 VALUES [('2024-09-01'), ('2024-10-01'))
)
DISTRIBUTED BY HASH(dataset_scope, service_type) BUCKETS 4
PROPERTIES (
    "replication_num" = "1",
    "enable_unique_key_merge_on_write" = "true",
    "dynamic_partition.enable" = "true",
    "dynamic_partition.time_unit" = "MONTH",
    "dynamic_partition.start" = "-240",
    "dynamic_partition.end" = "3",
    "dynamic_partition.prefix" = "p",
    "dynamic_partition.buckets" = "4"
);

CREATE TABLE IF NOT EXISTS gavist5g_warehouse.service_summary (
    dataset_scope VARCHAR(16) NOT NULL,
    service_category VARCHAR(64) NOT NULL,
    service_type VARCHAR(64) NOT NULL,
    traffic_bytes DOUBLE,
    avg_rtt_ms DOUBLE,
    peak_rtt_ms DOUBLE,
    event_count BIGINT NOT NULL
)
UNIQUE KEY(dataset_scope, service_category, service_type)
DISTRIBUTED BY HASH(dataset_scope, service_type) BUCKETS 4
PROPERTIES (
    "replication_num" = "1",
    "enable_unique_key_merge_on_write" = "true"
);

CREATE TABLE IF NOT EXISTS gavist5g_warehouse.ai_model_metrics (
    run_id VARCHAR(64),
    model VARCHAR(64),
    accuracy DOUBLE,
    macro_f1 DOUBLE,
    fit_seconds DOUBLE,
    train_windows INT,
    test_windows INT
)
UNIQUE KEY(run_id, model)
DISTRIBUTED BY HASH(model) BUCKETS 1
PROPERTIES (
    "replication_num" = "1"
);

CREATE TABLE IF NOT EXISTS gavist5g_warehouse.ai_confusion_matrix (
    run_id VARCHAR(64),
    model VARCHAR(64),
    actual_label VARCHAR(32),
    predicted_label VARCHAR(32),
    window_count INT
)
UNIQUE KEY(run_id, model, actual_label, predicted_label)
DISTRIBUTED BY HASH(model) BUCKETS 1
PROPERTIES (
    "replication_num" = "1"
);

CREATE TABLE IF NOT EXISTS gavist5g_warehouse.ai_clusters (
    run_id VARCHAR(64),
    session_id VARCHAR(255),
    window_start DATETIME,
    label_name VARCHAR(32),
    cluster INT,
    observed_seconds INT,
    mean_mbps DOUBLE,
    std_mbps DOUBLE,
    max_mbps DOUBLE,
    p95_mbps DOUBLE,
    burst_ratio DOUBLE
)
UNIQUE KEY(run_id, session_id, window_start)
DISTRIBUTED BY HASH(session_id) BUCKETS 4
PROPERTIES (
    "replication_num" = "1"
);

CREATE TABLE IF NOT EXISTS gavist5g_warehouse.ai_cluster_summary (
    run_id VARCHAR(64),
    cluster INT,
    label_name VARCHAR(32),
    window_count INT,
    avg_window_mbps DOUBLE,
    avg_burst_ratio DOUBLE
)
UNIQUE KEY(run_id, cluster, label_name)
DISTRIBUTED BY HASH(cluster) BUCKETS 1
PROPERTIES (
    "replication_num" = "1"
);

CREATE TABLE IF NOT EXISTS gavist5g_warehouse.ai_predictions (
    run_id VARCHAR(64),
    model VARCHAR(64),
    session_id VARCHAR(255),
    window_start DATETIME,
    actual_label VARCHAR(32),
    predicted_label VARCHAR(32),
    observed_seconds INT,
    mean_mbps DOUBLE,
    std_mbps DOUBLE,
    max_mbps DOUBLE,
    p95_mbps DOUBLE,
    burst_ratio DOUBLE
)
UNIQUE KEY(run_id, model, session_id, window_start)
DISTRIBUTED BY HASH(session_id) BUCKETS 4
PROPERTIES (
    "replication_num" = "1"
);
