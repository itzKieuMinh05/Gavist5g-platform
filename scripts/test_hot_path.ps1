<#
.SYNOPSIS
    End-to-end test of the HOT path: Kafka -> hot-stream (Spark) -> PostgreSQL -> Grafana.

.DESCRIPTION
    1. Validates the compose file and .env.credentials
    2. Starts hot-stream + grafana (and their dependencies) and waits for them
    3. Sends test records into Kafka with the data-producer
    4. Waits for hot.traffic_minute_agg in Postgres to fill and become stable
    5. Prints row counts, per-window summary and a sample
    6. Checks that Grafana is up and prints the time range to use in dashboards

.PARAMETER Limit
    Number of records the producer sends (passed as --limit). Default 2000.

.PARAMETER TimeoutSeconds
    Max time to wait for rows to appear in Postgres. Default 120.

.PARAMETER PgUser / PgDb
    Postgres user / database. If omitted, POSTGRES_USER / POSTGRES_DB are read from
    .env.credentials, falling back to gavist5g / gavist5g_warehouse.

.PARAMETER SkipProducer
    Do not send data; only check what is already in Postgres / Grafana.

.PARAMETER CleanStart
    DESTRUCTIVE: runs "docker compose down -v" first (asks for confirmation).
    Needed to repeat the test with the SAME data: the stream's watermark has already moved
    past those event times, so re-sent records would be dropped as late.

.EXAMPLE
    .\test_hot_path.ps1
    .\test_hot_path.ps1 -Limit 5000
    .\test_hot_path.ps1 -SkipProducer
    .\test_hot_path.ps1 -CleanStart

#>
[CmdletBinding()]
param(
    [int]$Limit = 2000,
    [int]$TimeoutSeconds = 120,
    [string]$PgUser,
    [string]$PgDb,
    [switch]$SkipProducer,
    [switch]$CleanStart
)

# Native commands (docker) write progress to stderr, so do not use 'Stop' here.
# Exit codes are checked explicitly instead.
$ErrorActionPreference = 'Continue'
$script:Failures = 0
$script:Warnings = 0

function Write-Step([string]$Number, [string]$Message) {
    Write-Host ""
    Write-Host "=== [$Number] $Message ===" -ForegroundColor Cyan
}
function Write-Ok([string]$Message)   { Write-Host "[OK]   $Message" -ForegroundColor Green }
function Write-Warn([string]$Message) { $script:Warnings++; Write-Host "[WARN] $Message" -ForegroundColor Yellow }
function Write-Fail([string]$Message) { $script:Failures++; Write-Host "[FAIL] $Message" -ForegroundColor Red }

function Get-EnvValue([string]$File, [string]$Key) {
    if (-not (Test-Path $File)) { return $null }
    $line = Select-String -Path $File -Pattern "^\s*$Key\s*=" | Select-Object -First 1
    if ($line) {
        return (($line.Line -split '=', 2)[1]).Trim().Trim('"').Trim("'")
    }
    return $null
}

function Get-ContainerId([string]$Service) {
    return (& docker compose ps -q $Service 2>$null | Select-Object -First 1)
}

function Get-ContainerState([string]$Id) {
    # Health status if the container has a healthcheck, otherwise its plain state.
    return (& docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' $Id 2>$null)
}

function Invoke-PsqlScalar([string]$Sql) {
    $out = & docker compose exec -T postgres psql -U $PgUser -d $PgDb -t -A -c $Sql 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    return (($out | Out-String).Trim())
}

function Show-Psql([string]$Sql) {
    & docker compose exec -T postgres psql -U $PgUser -d $PgDb -c $Sql
    if ($LASTEXITCODE -ne 0) { Write-Fail "psql query failed: $Sql" }
}

# --- Locate the project root (folder containing docker-compose.yml) -------------------------
$root = $PSScriptRoot
while ($root -and -not (Test-Path (Join-Path $root 'docker-compose.yml'))) {
    $parent = Split-Path $root -Parent
    if (-not $parent -or $parent -eq $root) { $root = $null; break }
    $root = $parent
}
if (-not $root) {
    Write-Host "[FAIL] docker-compose.yml not found in or above $PSScriptRoot" -ForegroundColor Red
    exit 1
}
Set-Location $root
Write-Host "Project root: $root"

# --- Step 0: prerequisites ---------------------------------------------------------------
Write-Step '0' 'Prerequisites'

$null = & docker version --format '{{.Server.Os}}' 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] Docker is not running. Start Docker Desktop and try again." -ForegroundColor Red
    exit 1
}
$osType = (& docker info --format '{{.OSType}}' 2>$null)
if ($osType -ne 'linux') {
    Write-Host "[FAIL] Docker is in '$osType' containers mode. Switch to Linux containers." -ForegroundColor Red
    exit 1
}
Write-Ok 'Docker is running (Linux containers)'

$envFile = Join-Path $root '.env.credentials'
if (-not (Test-Path $envFile)) {
    Write-Host "[FAIL] .env.credentials not found. Copy the example file to .env.credentials and fill it in." -ForegroundColor Red
    exit 1
}
Write-Ok '.env.credentials found'

if (-not $PgUser) { $PgUser = Get-EnvValue $envFile 'POSTGRES_USER' }
if (-not $PgDb)   { $PgDb   = Get-EnvValue $envFile 'POSTGRES_DB' }
if (-not $PgUser) { $PgUser = 'gavist5g' }
if (-not $PgDb)   { $PgDb   = 'gavist5g_warehouse' }
Write-Host "Postgres user/db: $PgUser / $PgDb"

& docker compose config --quiet
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] 'docker compose config' reported errors (see above)." -ForegroundColor Red
    exit 1
}
Write-Ok 'docker compose config is valid'

# --- Optional clean start ----------------------------------------------------------------
if ($CleanStart) {
    Write-Step '0b' 'Clean start'
    Write-Host "This runs 'docker compose down -v' and DELETES ALL volumes of this project" -ForegroundColor Yellow
    Write-Host "(Postgres, Kafka, RustFS, Doris, checkpoints, ...)." -ForegroundColor Yellow
    $answer = Read-Host "Type 'yes' to continue"
    if ($answer -ne 'yes') { Write-Host 'Cancelled.'; exit 1 }
    & docker compose --profile tools --profile jobs down -v
    if ($LASTEXITCODE -ne 0) { Write-Fail 'docker compose down -v failed'; exit 1 }
    Write-Ok 'Volumes removed'
}

# --- Step 1: start the HOT path services -------------------------------------------------
Write-Step '1' 'Start hot-stream and grafana (plus dependencies)'
& docker compose up -d hot-stream grafana
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] docker compose up failed (see above)." -ForegroundColor Red
    exit 1
}

# --- Step 2: wait for services -----------------------------------------------------------
Write-Step '2' 'Wait for services to be healthy'
$services = @('postgres', 'kafka', 'spark-master', 'spark-worker', 'grafana')
$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
foreach ($svc in $services) {
    $ok = $false
    while ((Get-Date) -lt $deadline) {
        $id = Get-ContainerId $svc
        if ($id) {
            $state = Get-ContainerState $id
            if ($state -eq 'healthy') { $ok = $true; break }
        }
        Start-Sleep -Seconds 3
    }
    if ($ok) { Write-Ok "$svc is healthy" } else { Write-Fail "$svc did not become healthy within $TimeoutSeconds s" }
}
if ($script:Failures -gt 0) {
    Write-Host "Aborting: dependencies are not healthy. Check 'docker compose ps' and 'docker compose logs <service>'." -ForegroundColor Red
    exit 1
}

# hot-stream has no healthcheck: give it a few seconds, then check it is still running.
Start-Sleep -Seconds 10
$hotId = Get-ContainerId 'hot-stream'
if ($hotId) {
    $info = (& docker inspect -f '{{.State.Status}}|{{.State.OOMKilled}}|{{.RestartCount}}' $hotId 2>$null)
    $parts = $info -split '\|'
    if ($parts[0] -eq 'running' -and $parts[1] -eq 'false' -and [int]$parts[2] -eq 0) {
        Write-Ok 'hot-stream is running'
    } elseif ($parts[1] -eq 'true') {
        Write-Fail 'hot-stream was OOM-killed. Raise mem_limit for hot-stream in docker-compose.yml (or lower --driver-memory) and Docker Desktop memory.'
    } else {
        Write-Fail "hot-stream state: $($parts[0]), restarts: $($parts[2]). See: docker compose logs --tail=80 hot-stream"
    }
} else {
    Write-Fail 'hot-stream container not found'
}
Write-Host ""
Write-Host "Last hot-stream log lines:"
& docker compose logs --tail=5 hot-stream

# --- Step 3: baseline + producer ---------------------------------------------------------
Write-Step '3' 'Send test data to Kafka'
$beforeRaw = Invoke-PsqlScalar 'SELECT count(*) FROM hot.traffic_minute_agg;'
if ($beforeRaw -notmatch '^\d+$') {
    Write-Fail "Could not query hot.traffic_minute_agg (user=$PgUser db=$PgDb). Check POSTGRES_USER / POSTGRES_DB or run postgres-schema."
    exit 1
}
$before = [int64]$beforeRaw
Write-Host "Rows in hot.traffic_minute_agg before producer: $before"

if ($SkipProducer) {
    Write-Host 'Skipping producer (-SkipProducer).'
} else {
    & docker compose --profile tools run --rm data-producer producer.py --limit $Limit
    if ($LASTEXITCODE -ne 0) {
        Write-Fail 'data-producer failed (see above).'
        exit 1
    }
    Write-Ok "Producer finished (--limit $Limit)"
}

# --- Step 4: wait for rows to appear and stabilise ---------------------------------------
Write-Step '4' 'Wait for hot-stream to write to Postgres'
Write-Host "Polling every 10 s until the row count stops changing (timeout $TimeoutSeconds s)..."
$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
$prev = -1
$stable = 0
$count = $before
while ((Get-Date) -lt $deadline) {
    $c = Invoke-PsqlScalar 'SELECT count(*) FROM hot.traffic_minute_agg;'
    if ($c -match '^\d+$') {
        $count = [int64]$c
        Write-Host ("  rows = {0}" -f $count)
        if ($count -eq $prev) { $stable++ } else { $stable = 0 }
        $prev = $count
        # New rows arrived and stopped changing -> done. If nothing new ever arrives,
        # give up after 3 unchanged polls (about 30 s).
        if ($count -gt 0 -and $stable -ge 1 -and ($SkipProducer -or $count -gt $before)) { break }
        if ($stable -ge 3) { break }
    }
    Start-Sleep -Seconds 10
}

if ($count -le 0) {
    Write-Fail 'hot.traffic_minute_agg is empty. Check: docker compose logs --tail=80 hot-stream'
} elseif (-not $SkipProducer -and $count -eq $before) {
    Write-Warn "No new rows were added (still $count). If you re-sent the same data, the stream's watermark already passed those event times and dropped them as late. Re-run with -CleanStart, or use a larger -Limit."
} else {
    Write-Ok "hot.traffic_minute_agg has $count rows"
}

# --- Step 5: inspect results -------------------------------------------------------------
Write-Step '5' 'Results in Postgres'
Write-Host "Windows summary:"
Show-Psql 'SELECT window_start, count(*) AS rows, sum(event_count) AS events FROM hot.traffic_minute_agg GROUP BY 1 ORDER BY 1;'

Write-Host "Sample rows:"
Show-Psql 'SELECT window_start, service_type, country, city, protocol, traffic_bytes, avg_rtt_ms, event_count FROM hot.traffic_minute_agg ORDER BY window_start DESC LIMIT 5;'

$totalEvents = Invoke-PsqlScalar 'SELECT coalesce(sum(event_count), 0) FROM hot.traffic_minute_agg;'
if ($totalEvents -match '^\d+$') {
    Write-Host "Total events aggregated: $totalEvents (producer sent $Limit in this run)"
    if (-not $SkipProducer -and $before -eq 0 -and [int64]$totalEvents -lt $Limit) {
        Write-Warn 'Fewer events than sent. A small gap is normal: the newest windows stay held back by the 2-minute watermark until later events arrive, and late events are dropped. Send another small batch to flush them.'
    }
}

# --- Step 6: Grafana ---------------------------------------------------------------------
Write-Step '6' 'Grafana'
try {
    $health = Invoke-RestMethod -Uri 'http://localhost:3000/api/health' -TimeoutSec 10
    if ($health.database -eq 'ok') { Write-Ok "Grafana is up (version $($health.version))" }
    else { Write-Warn "Grafana responded but database status is '$($health.database)'" }
} catch {
    Write-Fail 'Grafana is not reachable at http://localhost:3000'
}

$minTs = Invoke-PsqlScalar "SELECT to_char(min(window_start) AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI') FROM hot.traffic_minute_agg;"
$maxTs = Invoke-PsqlScalar "SELECT to_char(max(window_end) AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI') FROM hot.traffic_minute_agg;"
Write-Host ""
Write-Host "Open http://localhost:3000 and log in with GRAFANA_ADMIN_USER / GRAFANA_ADMIN_PASSWORD (.env.credentials)."
Write-Host "Connections > Data sources > PostgreSQL > Save & test, then open the provisioned dashboard or Explore."
if ($minTs -and $maxTs) {
    Write-Host "Set an ABSOLUTE time range in Grafana (timezone UTC): $minTs  ->  $maxTs" -ForegroundColor Yellow
    Write-Host "(The data has historical timestamps, so 'Last 6 hours' will show nothing.)"
}

# --- Summary -----------------------------------------------------------------------------
Write-Host ""
if ($script:Failures -gt 0) {
    Write-Host "HOT path test FAILED ($($script:Failures) failure(s), $($script:Warnings) warning(s))." -ForegroundColor Red
    exit 1
}
Write-Host "HOT path test PASSED ($($script:Warnings) warning(s))." -ForegroundColor Green
exit 0