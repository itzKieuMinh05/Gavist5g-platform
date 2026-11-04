# Superset dashboards

Superset registers two sources at startup:

- `GAVIST 5G HOT PostgreSQL` for `hot.traffic_minute_agg`.
- `GAVIST 5G COLD Apache Doris` for `traffic_hourly`, `traffic_daily`, and `service_summary`.

Build realtime dashboards from the HOT minute aggregates and historical OLAP dashboards from Doris. Superset metadata uses SQLite in the persistent home volume for local single-instance use; it is not the analytics warehouse.
