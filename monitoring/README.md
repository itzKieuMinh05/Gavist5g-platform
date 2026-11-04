# Monitoring

Prometheus scrape configuration and exporters live under `infrastructure/prometheus` and `docker-compose.yml`. Start them with:

```powershell
docker compose --profile monitoring up -d prometheus kafka-exporter node-exporter cadvisor
```

Prometheus scrapes Kafka Exporter, Spark master/worker/applications, Doris FE (`doris-fe:8030/metrics`) and BE (`doris-be:8040/metrics`), Node Exporter, cAdvisor, and Grafana. Check target health at `http://localhost:9090/targets`. Traffic events remain in PostgreSQL, RustFS, and Doris, not Prometheus.
