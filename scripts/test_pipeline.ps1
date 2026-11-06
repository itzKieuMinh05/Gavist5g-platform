$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if (-not (Test-Path ".env.credentials")) {
    throw "Missing .env.credentials. Copy .env.credentials.example to .env.credentials and set local credentials first."
}

$settings = @{}
Get-Content ".env.credentials" | ForEach-Object {
    if ($_ -match '^([^#=]+)=(.*)$') {
        $settings[$matches[1].Trim()] = $matches[2].Trim()
    }
}
$bucket = if ($settings.RUSTFS_BUCKET) { $settings.RUSTFS_BUCKET } else { "gavist5g" }
$postgresUser = if ($settings.POSTGRES_USER) { $settings.POSTGRES_USER } else { "gavist5g" }
$postgresDb = if ($settings.POSTGRES_DB) { $settings.POSTGRES_DB } else { "gavist5g_warehouse" }
$dorisUser = if ($settings.DORIS_USER) { $settings.DORIS_USER } else { "gavist5g" }
$dorisDb = if ($settings.DORIS_DB) { $settings.DORIS_DB } else { "gavist5g_warehouse" }
$env:DATASET_HOST_DIR = (Resolve-Path ".\data").Path
$runId = (Get-Date).ToUniversalTime().ToString("yyyyMMddHHmmssfff")
$topic = "gavist5g-test-$runId"
$hotTable = "hot.traffic_minute_test_$runId"
$tableSuffix = "_test_$runId"
$rawPath = "s3a://$bucket/raw/test/$runId"
$processedPath = "s3a://$bucket/processed/test/$runId"
$checkpointRoot = "/tmp/spark-checkpoints/test/$runId"

function Invoke-Compose {
    param([string[]]$Arguments)
    & docker compose @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "docker compose $($Arguments -join ' ') failed with exit code $LASTEXITCODE"
    }
}

function Invoke-SparkJob {
    param([string[]]$Arguments)
    $service = $Arguments[0]
    $sparkArguments = $Arguments[1..($Arguments.Length - 1)]
    Invoke-Compose @(
        "--profile", "jobs", "run", "--use-aliases", "--rm", $service,
        "/opt/spark/bin/spark-submit",
        "--master", "spark://spark-master:7077",
        "--deploy-mode", "client",
        "--executor-memory", "512m",
        "--conf", "spark.cores.max=1",
        "--conf", "spark.driver.host=$service",
        "--conf", "spark.driver.bindAddress=0.0.0.0",
        $sparkArguments
    )
}

Write-Host "[1/7] Validate Compose and start the platform"
Invoke-Compose @("config", "--quiet")
Invoke-Compose @("up", "-d", "--build")
Invoke-Compose @("run", "--rm", "kafka-init")
Invoke-Compose @("run", "--rm", "rustfs-init")
Invoke-Compose @("exec", "-T", "postgres", "psql", "-U", $postgresUser, "-d", $postgresDb, "-v", "ON_ERROR_STOP=1", "-f", "/docker-entrypoint-initdb.d/03_migrate_traffic_tables.sql")

Write-Host "[2/7] Create isolated Kafka topic $topic"
Invoke-Compose @("exec", "-T", "kafka", "kafka-topics", "--bootstrap-server", "kafka:9092", "--create", "--if-not-exists", "--topic", $topic, "--partitions", "1", "--replication-factor", "1")
Invoke-Compose @("exec", "-T", "kafka", "kafka-topics", "--bootstrap-server", "kafka:9092", "--describe", "--topic", $topic)

Write-Host "[3/7] Publish six events from the official CSV"
Invoke-Compose @("--profile", "tools", "run", "--build", "--rm", "--no-deps", "-e", "KAFKA_TOPIC=$topic", "-e", "DATASET_DIR=/data/Global/Video Streaming/YouTubeTampereAgg.csv", "-e", "REPLAY_SPEED=0", "-e", "REPLAY_INTERVAL_MS=0", "data-producer", "producer.py", "--limit", "6")

Write-Host "[4/7] Create an isolated HOT table and run HOT Structured Streaming"
Invoke-Compose @("exec", "-T", "postgres", "psql", "-U", $postgresUser, "-d", $postgresDb, "-v", "ON_ERROR_STOP=1", "-c", "CREATE TABLE $hotTable (LIKE hot.traffic_minute_agg INCLUDING ALL);")
Invoke-SparkJob @("hot-backfill", "/opt/spark-apps/hot/hot_stream.py", "--topic", $topic, "--once", "--checkpoint", "$checkpointRoot/hot", "--table", $hotTable)

Write-Host "[5/7] Run COLD raw ingestion into RustFS Parquet"
Invoke-SparkJob @("cold-raw-test", "/opt/spark-apps/cold/raw_stream.py", "--topic", $topic, "--once", "--checkpoint", "$checkpointRoot/cold", "--output-path", $rawPath)

Write-Host "[6/7] Run cold batch analytics into RustFS Parquet and Doris"
Invoke-SparkJob @(
    "cold-batch",
    "/opt/spark-apps/cold/batch_to_warehouse.py",
    "--input-path", $rawPath,
    "--processed-path", $processedPath,
    "--table-suffix", $tableSuffix
)

Write-Host "[7/7] Verify HOT PostgreSQL and COLD Doris tables"
$hotCount = & docker compose exec -T postgres psql -U $postgresUser -d $postgresDb -Atc "SELECT COALESCE(SUM(event_count), 0) FROM $hotTable;"
if ($LASTEXITCODE -ne 0) {
    throw "Could not query the HOT test table."
}
$query = "SELECT (SELECT COALESCE(SUM(event_count), 0) FROM traffic_hourly$tableSuffix), (SELECT COALESCE(SUM(event_count), 0) FROM traffic_daily$tableSuffix), (SELECT COALESCE(SUM(event_count), 0) FROM service_summary$tableSuffix);"
$counts = & docker compose --profile tools run --rm -T doris-client --host=doris-fe --port=9030 --user=$dorisUser --database=$dorisDb --batch --skip-column-names --execute $query
if ($LASTEXITCODE -ne 0) {
    throw "Could not query the COLD Doris test tables."
}
$hotValue = [int](($hotCount | Select-Object -Last 1).Trim())
$values = ($counts | Select-Object -Last 1).Split("`t") | ForEach-Object { [int]$_.Trim() }
if ($values.Count -ne 3 -or $hotValue -ne 6 -or ($values | Where-Object { $_ -ne 6 }).Count -gt 0) {
    throw "Pipeline wrote incomplete test results. HOT: $hotValue; COLD: $($values -join ', ')"
}
Write-Host "PASS: HOT=$hotValue, hourly=$($values[0]), daily=$($values[1]), service=$($values[2])"
Write-Host "RustFS raw test data: $rawPath"
Write-Host "RustFS processed test data: $processedPath"
Invoke-Compose @("exec", "-T", "kafka", "kafka-topics", "--bootstrap-server", "kafka:9092", "--delete", "--topic", $topic)
