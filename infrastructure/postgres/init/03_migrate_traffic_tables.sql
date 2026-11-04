DO $$
BEGIN
    IF to_regclass('hot.traffic_minute_agg') IS NOT NULL THEN
        IF NOT EXISTS (
            SELECT 1
            FROM pg_constraint
            WHERE conrelid = to_regclass('hot.traffic_minute_agg')
              AND conname = 'pk_traffic_minute_agg'
        ) THEN
            IF to_regclass('hot.traffic_minute_agg_pre_lambda_legacy') IS NOT NULL THEN
                RAISE EXCEPTION 'hot.traffic_minute_agg_pre_lambda_legacy already exists; preserve or rename it before migration';
            END IF;
            ALTER TABLE hot.traffic_minute_agg RENAME TO traffic_minute_agg_pre_lambda_legacy;
        END IF;
    END IF;

    IF to_regclass('warehouse.traffic_hourly') IS NOT NULL THEN
        IF to_regclass('warehouse.traffic_hourly_lambda_legacy') IS NOT NULL THEN
            RAISE EXCEPTION 'warehouse.traffic_hourly_lambda_legacy already exists; preserve or rename it before migration';
        END IF;
        ALTER TABLE warehouse.traffic_hourly RENAME TO traffic_hourly_lambda_legacy;
    END IF;

    IF to_regclass('warehouse.traffic_daily') IS NOT NULL THEN
        IF to_regclass('warehouse.traffic_daily_lambda_legacy') IS NOT NULL THEN
            RAISE EXCEPTION 'warehouse.traffic_daily_lambda_legacy already exists; preserve or rename it before migration';
        END IF;
        ALTER TABLE warehouse.traffic_daily RENAME TO traffic_daily_lambda_legacy;
    END IF;

    IF to_regclass('warehouse.service_summary') IS NOT NULL THEN
        IF to_regclass('warehouse.service_summary_lambda_legacy') IS NOT NULL THEN
            RAISE EXCEPTION 'warehouse.service_summary_lambda_legacy already exists; preserve or rename it before migration';
        END IF;
        ALTER TABLE warehouse.service_summary RENAME TO service_summary_lambda_legacy;
    END IF;
END
$$;

\ir 02_traffic_tables.sql
