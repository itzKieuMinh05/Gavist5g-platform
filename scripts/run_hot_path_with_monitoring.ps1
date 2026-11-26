<#
.SYNOPSIS
    Runs the HOT path (Kafka -> hot-stream/Spark -> PostgreSQL -> Grafana) and, in the same run,
    measures benchmark metrics and performs monitoring checks.

.DESCRIPTION
    MONITORING checks
      - service health, hot-stream restarts / OOM kills
      - Prometheus scrape targets (up / down)
      - kafka-exporter: topic offsets (messages really written to Kafka)
      - Grafana datasources (PostgreSQL, Prometheus) health through the Grafana API
      - Spark micro-batch duration vs. the trigger interval (can the stream keep up?)
      - container memory peak vs. its limit (OOM risk)
      - Postgres write pattern (inserts vs. updates on hot.traffic_minute_agg)
      - captured-events ratio (producer records vs. events aggregated)

    BENCHMARK metrics (per run)
      - producer duration and rate (includes docker container start-up)
      - time to first row, to 50 % / 95 % of the events, to completion; ingest throughput
      - Spark micro-batch stats parsed from the hot-stream log (batches, trigger ms, rows/s)
      - Postgres query latency (server-side Execution Time, median / max of N runs)
      - peak CPU and memory per container (docker stats sampling during the run)

    Results are written to benchmark\results\ (one JSON per run + one CSV with a row per run).

.PARAMETER Limit
    Records sent by the producer (--limit). Use e.g. 2000, 10000, 50000 for a scaling test.

.PARAMETER CleanStart
    DESTRUCTIVE: "docker compose down -v" first (asks for confirmation). Use it for comparable runs:
    without it the stream's watermark has already passed the replayed event times, and re-sent
    records are dropped as late.

.PARAMETER MonitoringOnly
    Do not run the producer / timeline. Only run the monitoring checks and the query benchmark
    against the current state of the stack.

.EXAMPLE
    .\run_hot_path_with_benchmark_and_monitoring.ps1 -CleanStart
    .\run_hot_path_with_benchmark_and_monitoring.ps1 -CleanStart -Limit 10000
    .\run_hot_path_with_benchmark_and_monitoring.ps1 -MonitoringOnly

.NOTES
    Put it in the project root (next to docker-compose.yml) or a subfolder such as scripts\.
    If PowerShell blocks it:
        powershell -ExecutionPolicy Bypass -File .\run_hot_path_with_benchmark_and_monitoring.ps1
    For a trustworthy benchmark: same Docker CPU/RAM settings, nothing else heavy running,
    -CleanStart for every run, and repeat 3 times (take the median from the CSV).
#>
[CmdletBinding()]
param(
    [int]$Limit = 2000,
    [int]$TimeoutSeconds = 240,
    [int]$PollSeconds = 1,
    [int]$SettleSeconds = 20,
    [int]$WatermarkMinutes = 2,
    [int]$QueryRepeats = 5,
    [int]$SparkTriggerSeconds = 10,
    [string]$PgUser,
    [string]$PgDb,
    [string]$GrafanaUser,
    [string]$GrafanaPassword,
    [string]$PrometheusUrl = 'http://localhost:9090',
    [string]$GrafanaUrl = 'http://localhost:3000',
    [string]$KafkaExporterUrl = 'http://localhost:9308',
    [string]$Topic = 'gavist5g_traffic',
    [switch]$CleanStart,
    [switch]$MonitoringOnly
)

# docker writes progress to stderr; do not use 'Stop'. Exit codes are checked explicitly.
$ErrorActionPreference = 'Continue'
$inv = [Globalization.CultureInfo]::InvariantCulture
$script:Checks = New-Object System.Collections.ArrayList
$script:Failures = 0
$script:Warnings = 0

# ---------------------------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------------------------
function Write-Step([string]$Number, [string]$Message) {
    Write-Host ""
    Write-Host "=== [$Number] $Message ===" -ForegroundColor Cyan
}
function Add-Check([string]$Status, [string]$Name, [string]$Detail) {
    [void]$script:Checks.Add([pscustomobject]@{ Status = $Status; Check = $Name; Detail = $Detail })
    switch ($Status) {
        'OK'   { Write-Host "[OK]   $Name - $Detail" -ForegroundColor Green }
        'WARN' { $script:Warnings++; Write-Host "[WARN] $Name - $Detail" -ForegroundColor Yellow }
        'FAIL' { $script:Failures++; Write-Host "[FAIL] $Name - $Detail" -ForegroundColor Red }
        default { Write-Host "[INFO] $Name - $Detail" }
    }
}

# ---------------------------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------------------------
function Get-EnvValue([string]$File, [string]$Key) {
    if (-not (Test-Path $File)) { return $null }
    $line = Select-String -Path $File -Pattern "^\s*$Key\s*=" | Select-Object -First 1
    if ($line) { return (($line.Line -split '=', 2)[1]).Trim().Trim('"').Trim("'") }
    return $null
}

function Get-ContainerId([string]$Service) {
    return (& docker compose ps -q $Service 2>$null | Select-Object -First 1)
}

function Get-ContainerState([string]$Id) {
    return (& docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' $Id 2>$null)
}

function Invoke-PsqlScalar([string]$Sql) {
    $out = & docker compose exec -T postgres psql -U $PgUser -d $PgDb -t -A -c $Sql 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    return (($out | Out-String).Trim())
}

function Invoke-Api([string]$Uri, [hashtable]$Headers = @{}, [int]$TimeoutSec = 10) {
    try { return Invoke-RestMethod -Uri $Uri -Headers $Headers -TimeoutSec $TimeoutSec -ErrorAction Stop }
    catch { return $null }
}

function Get-Median([double[]]$Values) {
    if (-not $Values -or $Values.Count -eq 0) { return $null }
    $s = @($Values | Sort-Object)
    $m = [int][math]::Floor($s.Count / 2)
    if ($s.Count % 2 -eq 1) { return $s[$m] }
    return (($s[$m - 1] + $s[$m]) / 2)
}

function Convert-ToMiB([string]$Text) {
    $m = [regex]::Match($Text, '^\s*([0-9.]+)\s*([A-Za-z]+)')
    if (-not $m.Success) { return 0.0 }
    $v = [double]::Parse($m.Groups[1].Value, $inv)
    switch ($m.Groups[2].Value) {
        'B'   { return $v / 1048576 }
        'KiB' { return $v / 1024 }
        'MiB' { return $v }
        'GiB' { return $v * 1024 }
        'kB'  { return $v * 1000 / 1048576 }
        'MB'  { return $v * 1000000 / 1048576 }
        'GB'  { return $v * 1000000000 / 1048576 }
        default { return $v }
    }
}

function Round2($v) { if ($null -eq $v) { return $null } else { return [math]::Round([double]$v, 2) } }

# Flattens nested arrays (Invoke-RestMethod in Windows PowerShell 5.1 returns a JSON array as ONE object).
function Expand-Items($Items) { foreach ($i in @($Items)) { foreach ($j in @($i)) { $j } } }

# Sum of current offsets of the topic, read directly from kafka-exporter (no Prometheus scrape delay).
function Get-KafkaTopicOffset {
    try {
        $content = (Invoke-WebRequest -UseBasicParsing -Uri "$KafkaExporterUrl/metrics" -TimeoutSec 10 -ErrorAction Stop).Content
    } catch { return $null }
    $sum = 0.0
    $found = $false
    foreach ($line in ($content -split "`n")) {
        if ($line -match '^kafka_topic_partition_current_offset\{[^}]*topic="([^"]+)"[^}]*\}\s+([0-9.eE+-]+)') {
            if ($Matches[1] -eq $Topic) {
                $sum += [double]::Parse($Matches[2], $inv)
                $found = $true
            }
        }
    }
    if ($found) { return $sum }
    return $null
}

# Parses the "Streaming query made progress" blocks Spark prints to the log.
function Get-SparkProgressStats([string]$Text) {
    $chunks = $Text -split 'Streaming query made progress:'
    $triggers = @()
    $rates = @()
    $inputRows = 0.0
    $batches = 0
    for ($i = 1; $i -lt $chunks.Count; $i++) {
        $c = $chunks[$i]
        $n = [regex]::Match($c, '"numInputRows"\s*:\s*(\d+)')
        if (-not $n.Success) { continue }
        $rowsInBatch = [double]::Parse($n.Groups[1].Value, $inv)
        if ($rowsInBatch -le 0) { continue }
        $batches++
        $inputRows += $rowsInBatch
        $t = [regex]::Match($c, '"triggerExecution"\s*:\s*(\d+)')
        if ($t.Success) { $triggers += [double]::Parse($t.Groups[1].Value, $inv) }
        $r = [regex]::Match($c, '"processedRowsPerSecond"\s*:\s*([0-9.eE+-]+)')
        if ($r.Success) { $rates += [double]::Parse($r.Groups[1].Value, $inv) }
    }
    if ($batches -eq 0) { return $null }
    return [pscustomobject]@{
        Batches       = $batches
        InputRows     = $inputRows
        AvgTriggerMs  = if ($triggers.Count) { ($triggers | Measure-Object -Average).Average } else { $null }
        MaxTriggerMs  = if ($triggers.Count) { ($triggers | Measure-Object -Maximum).Maximum } else { $null }
        AvgRowsPerSec = if ($rates.Count) { ($rates | Measure-Object -Average).Average } else { $null }
        PeakRowsPerSec = if ($rates.Count) { ($rates | Measure-Object -Maximum).Maximum } else { $null }
    }
}

# ---------------------------------------------------------------------------------------------
# Locate project root
# ---------------------------------------------------------------------------------------------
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

# ---------------------------------------------------------------------------------------------
# [0] Prerequisites
# ---------------------------------------------------------------------------------------------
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
$dockerCpus = (& docker info --format '{{.NCPU}}' 2>$null)
$dockerMemBytes = (& docker info --format '{{.MemTotal}}' 2>$null)
$dockerMemGiB = if ($dockerMemBytes -match '^\d+$') { [math]::Round([double]$dockerMemBytes / 1GB, 1) } else { $null }
Write-Host "Docker resources: $dockerCpus CPUs, $dockerMemGiB GiB RAM"

$envFile = Join-Path $root '.env.credentials'
if (-not (Test-Path $envFile)) {
    Write-Host "[FAIL] .env.credentials not found. Copy the example file to .env.credentials and fill it in." -ForegroundColor Red
    exit 1
}
if (-not $PgUser)          { $PgUser = Get-EnvValue $envFile 'POSTGRES_USER' }
if (-not $PgDb)            { $PgDb = Get-EnvValue $envFile 'POSTGRES_DB' }
if (-not $GrafanaUser)     { $GrafanaUser = Get-EnvValue $envFile 'GRAFANA_ADMIN_USER' }
if (-not $GrafanaPassword) { $GrafanaPassword = Get-EnvValue $envFile 'GRAFANA_ADMIN_PASSWORD' }
if (-not $PgUser) { $PgUser = 'gavist5g' }
if (-not $PgDb)   { $PgDb = 'gavist5g_warehouse' }
Write-Host "Postgres user/db: $PgUser / $PgDb"

& docker compose config --quiet
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] 'docker compose config' reported errors (see above)." -ForegroundColor Red
    exit 1
}

if ($CleanStart) {
    Write-Host ""
    Write-Host "-CleanStart runs 'docker compose down -v' and DELETES ALL volumes of this project" -ForegroundColor Yellow
    Write-Host "(Postgres, Kafka, RustFS, Doris, Spark checkpoints, Grafana/Prometheus data, ...)." -ForegroundColor Yellow
    $answer = Read-Host "Type 'yes' to continue"
    if ($answer -ne 'yes') { Write-Host 'Cancelled.'; exit 1 }
    & docker compose --profile tools --profile jobs down -v
    if ($LASTEXITCODE -ne 0) { Write-Host '[FAIL] docker compose down -v failed' -ForegroundColor Red; exit 1 }
}

# ---------------------------------------------------------------------------------------------
# [1] Start HOT path + monitoring services
# ---------------------------------------------------------------------------------------------
Write-Step '1' 'Start HOT path and monitoring services'
& docker compose up -d hot-stream grafana prometheus kafka-exporter cadvisor
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] docker compose up failed (see above)." -ForegroundColor Red
    exit 1
}

# ---------------------------------------------------------------------------------------------
# [2] Wait for services (monitoring: health)
# ---------------------------------------------------------------------------------------------
Write-Step '2' 'Wait for services to be healthy'
$deadline = (Get-Date).AddSeconds(180)
foreach ($svc in @('postgres', 'kafka', 'spark-master', 'spark-worker', 'grafana', 'prometheus')) {
    $ok = $false
    while ((Get-Date) -lt $deadline) {
        $id = Get-ContainerId $svc
        if ($id -and (Get-ContainerState $id) -eq 'healthy') { $ok = $true; break }
        Start-Sleep -Seconds 3
    }
    if ($ok) { Add-Check 'OK' "service:$svc" 'healthy' } else { Add-Check 'FAIL' "service:$svc" 'not healthy in time' }
}
foreach ($svc in @('kafka-exporter', 'cadvisor')) {
    $ok = $false
    $svcState = $null
    $until = (Get-Date).AddSeconds(60)
    while ((Get-Date) -lt $until) {
        $id = Get-ContainerId $svc
        if ($id) {
            $svcState = Get-ContainerState $id
            if ($svcState -eq 'running' -or $svcState -eq 'healthy') { $ok = $true; break }
        }
        Start-Sleep -Seconds 3
    }
    if ($ok) { Add-Check 'OK' "service:$svc" $svcState }
    else { Add-Check 'WARN' "service:$svc" "state '$svcState' after 60 s (its metrics may be missing)" }
}
if ($script:Failures -gt 0) {
    Write-Host "Aborting: core services are not healthy. See 'docker compose ps' / 'docker compose logs <service>'." -ForegroundColor Red
    exit 1
}

Start-Sleep -Seconds 10
$hotId = Get-ContainerId 'hot-stream'
if (-not $hotId) { Write-Host '[FAIL] hot-stream container not found' -ForegroundColor Red; exit 1 }
$hotState = (& docker inspect -f '{{.State.Status}}|{{.State.OOMKilled}}|{{.RestartCount}}' $hotId 2>$null) -split '\|'
$hotRestartsAtStart = [int]$hotState[2]
if ($hotState[0] -eq 'running') { Add-Check 'OK' 'hot-stream' 'running' }
else { Add-Check 'FAIL' 'hot-stream' "state=$($hotState[0]); see: docker compose logs --tail=80 hot-stream"; exit 1 }

# ---------------------------------------------------------------------------------------------
# [3] Baselines + Prometheus targets
# ---------------------------------------------------------------------------------------------
Write-Step '3' 'Baselines and Prometheus targets'

$baseRaw = Invoke-PsqlScalar 'SELECT count(*), coalesce(sum(event_count), 0) FROM hot.traffic_minute_agg;'
if ($baseRaw -notmatch '^\d+\|\d+$') {
    Write-Host "[FAIL] Cannot query hot.traffic_minute_agg (user=$PgUser db=$PgDb). Check POSTGRES_USER / POSTGRES_DB." -ForegroundColor Red
    exit 1
}
$baseParts = $baseRaw -split '\|'
$baseRows = [int64]$baseParts[0]
$baseEvents = [int64]$baseParts[1]
Write-Host "Baseline: $baseRows rows, $baseEvents events in hot.traffic_minute_agg"
if ($baseEvents -gt 0 -and -not $CleanStart -and -not $MonitoringOnly) {
    Add-Check 'WARN' 'baseline' "table already holds $baseEvents events; results are not reproducible (re-sent data may be dropped as late). Use -CleanStart."
}

$pgStatSql = "SELECT coalesce(n_tup_ins, 0), coalesce(n_tup_upd, 0) FROM pg_stat_user_tables WHERE schemaname = 'hot' AND relname = 'traffic_minute_agg';"
$statBase = Invoke-PsqlScalar $pgStatSql
$insBase = 0; $updBase = 0
if ($statBase -match '^\d+\|\d+$') { $p = $statBase -split '\|'; $insBase = [int64]$p[0]; $updBase = [int64]$p[1] }

# kafka-exporter may start before kafka-init has created the topic: wait until it reports the topic.
$kafkaBase = $null
$until = (Get-Date).AddSeconds(60)
while ((Get-Date) -lt $until) {
    $kafkaBase = Get-KafkaTopicOffset
    if ($null -ne $kafkaBase) { break }
    Start-Sleep -Seconds 5
}
if ($null -eq $kafkaBase) {
    if ($CleanStart) {
        $kafkaBase = 0.0
        Add-Check 'INFO' 'kafka-exporter' "topic '$Topic' not reported yet; assuming 0 messages after -CleanStart"
    } else {
        Add-Check 'WARN' 'kafka-exporter' "no offsets for topic '$Topic' at $KafkaExporterUrl; Kafka offset check skipped"
    }
}

# Prometheus targets (give Prometheus up to ~40 s for its first scrapes)
$targets = $null
for ($i = 0; $i -lt 8; $i++) {
    $resp = Invoke-Api "$PrometheusUrl/api/v1/targets"
    if ($resp -and $resp.data) {
        $targets = @($resp.data.activeTargets)
        if (-not ($targets | Where-Object { $_.health -eq 'unknown' })) { break }
    }
    Start-Sleep -Seconds 5
}
if ($targets) {
    # Targets of services that are not running in this test (Doris, node-exporter, COLD stream, ...) are skipped.
    $running = @(& docker compose ps --services --status running 2>$null)
    $knownRunning = ($LASTEXITCODE -eq 0 -and $running.Count -gt 0)
    $active = @()
    $skipped = @()
    foreach ($t in $targets) {
        $h = $null
        try { $h = ([uri]$t.scrapeUrl).Host } catch { $h = $null }
        if ($t.health -ne 'up' -and $knownRunning -and $h -and $h -ne 'localhost' -and ($running -notcontains $h)) { $skipped += $t }
        else { $active += $t }
    }
    $up = @($active | Where-Object { $_.health -eq 'up' })
    $down = @($active | Where-Object { $_.health -ne 'up' })
    Add-Check 'INFO' 'prometheus' "$($up.Count) target(s) up, $($down.Count) down, $($skipped.Count) skipped (service not running in this test)"
    foreach ($t in $up)      { Write-Host ("         up    {0}  {1}" -f $t.labels.job, $t.scrapeUrl) }
    foreach ($t in $skipped) { Write-Host ("         skip  {0}  {1}" -f $t.labels.job, $t.scrapeUrl) -ForegroundColor DarkGray }
    foreach ($t in $down)    { Write-Host ("         DOWN  {0}  {1}  {2}" -f $t.labels.job, $t.scrapeUrl, $t.lastError) -ForegroundColor Yellow }
    if ($down.Count -gt 0) { Add-Check 'WARN' 'prometheus-targets' "$($down.Count) target(s) of running services are down (jobs: $((($down | ForEach-Object { $_.labels.job }) | Sort-Object -Unique) -join ', '))" }
    else { Add-Check 'OK' 'prometheus-targets' 'all targets of running services are up' }
} else {
    Add-Check 'WARN' 'prometheus' "cannot read targets from $PrometheusUrl"
}

# ---------------------------------------------------------------------------------------------
# [4] Benchmark run: producer + timeline
# ---------------------------------------------------------------------------------------------
$samples = New-Object System.Collections.ArrayList
$peak = @{}
$producerSeconds = $null
$published = $null
$firstRowT = $null; $t50 = $null; $t95 = $null; $completeT = $null
$lastEvents = $baseEvents
$lastRows = $baseRows
$totalSeconds = 0

$ids = @{}
foreach ($s in @('hot-stream', 'spark-worker', 'spark-master', 'kafka', 'postgres', 'grafana', 'prometheus', 'kafka-exporter', 'cadvisor')) {
    $cid = Get-ContainerId $s
    if ($cid) { $ids[$s] = $cid }
}

function Update-PeakFromLine([string]$Line) {
    $p = $Line.Trim() -split '\|'
    if ($p.Count -lt 3 -or $p[0].Length -lt 6) { return }
    $svc = $null
    foreach ($k in $ids.Keys) { if ($ids[$k].StartsWith($p[0])) { $svc = $k } }
    if (-not $svc) { return }
    $cpu = 0.0
    [void][double]::TryParse($p[1].Trim().TrimEnd('%'), [Globalization.NumberStyles]::Float, $inv, [ref]$cpu)
    $memParts = $p[2] -split '/'
    $used = Convert-ToMiB $memParts[0]
    $limit = if ($memParts.Count -gt 1) { Convert-ToMiB $memParts[1] } else { 0.0 }
    if (-not $peak.ContainsKey($svc)) { $peak[$svc] = [pscustomobject]@{ Service = $svc; PeakCpuPct = 0.0; PeakMemMiB = 0.0; LimitMiB = $limit } }
    if ($cpu -gt $peak[$svc].PeakCpuPct) { $peak[$svc].PeakCpuPct = $cpu }
    if ($used -gt $peak[$svc].PeakMemMiB) { $peak[$svc].PeakMemMiB = $used }
    $peak[$svc].LimitMiB = $limit
}

# One-off snapshot (used for -MonitoringOnly and as a fallback).
function Sample-Stats {
    $idList = @($ids.Values)
    $lines = & docker stats --no-stream --format '{{.ID}}|{{.CPUPerc}}|{{.MemUsage}}' @idList 2>$null
    foreach ($line in $lines) { Update-PeakFromLine "$line" }
}

# Continuous sampling in a background process, so it does not slow down the polling loop.
$statsFile = Join-Path $env:TEMP 'hotpath_stats_out.txt'
$statsErrFile = Join-Path $env:TEMP 'hotpath_stats_err.txt'
$script:statsProc = $null
function Start-StatsCollector {
    Remove-Item $statsFile, $statsErrFile -ErrorAction SilentlyContinue
    $a = @('stats', '--format', '{{.ID}}|{{.CPUPerc}}|{{.MemUsage}}') + @($ids.Values)
    $script:statsProc = Start-Process -FilePath 'docker' -ArgumentList $a -NoNewWindow -PassThru `
        -RedirectStandardOutput $statsFile -RedirectStandardError $statsErrFile
}
function Stop-StatsCollector {
    if ($script:statsProc) {
        try { if (-not $script:statsProc.HasExited) { Stop-Process -Id $script:statsProc.Id -Force } } catch { }
        $script:statsProc = $null
    }
    if (Test-Path $statsFile) {
        $text = Get-Content $statsFile -Raw
        if ($text) {
            $text = $text -replace '\x1b\[[0-9;?]*[A-Za-z]', ''
            foreach ($line in ($text -split "[`r`n]+")) { if ($line) { Update-PeakFromLine $line } }
        }
    }
    if ($peak.Count -eq 0) { Sample-Stats }
}

if (-not $MonitoringOnly) {
    Write-Step '4' "Benchmark run: producer (--limit $Limit) and ingest timeline"
    Start-StatsCollector

    $outFile = Join-Path $env:TEMP 'hotpath_producer_out.txt'
    $errFile = Join-Path $env:TEMP 'hotpath_producer_err.txt'
    Remove-Item $outFile, $errFile -ErrorAction SilentlyContinue

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $proc = Start-Process -FilePath 'docker' -NoNewWindow -PassThru `
        -ArgumentList @('compose', '--profile', 'tools', 'run', '--rm', 'data-producer', 'producer.py', '--limit', [string]$Limit) `
        -RedirectStandardOutput $outFile -RedirectStandardError $errFile
    $null = $proc.Handle   # keep the handle so ExitCode / ExitTime stay available

    $lastChangeT = 0.0
    $producerEndT = $null
    $prevEvents = $baseEvents
    Write-Host "Polling Postgres every ~$PollSeconds s (settle = $SettleSeconds s without change, timeout = $TimeoutSeconds s)..."

    while ($true) {
        $t = $sw.Elapsed.TotalSeconds

        $raw = Invoke-PsqlScalar 'SELECT count(*), coalesce(sum(event_count), 0) FROM hot.traffic_minute_agg;'
        if ($raw -match '^\d+\|\d+$') {
            $pp = $raw -split '\|'
            $lastRows = [int64]$pp[0]
            $lastEvents = [int64]$pp[1]
            [void]$samples.Add([pscustomobject]@{ T = Round2 $t; Rows = $lastRows; Events = $lastEvents })
            if ($lastEvents -ne $prevEvents) {
                $lastChangeT = $t
                if ($null -eq $firstRowT -and $lastEvents -gt $baseEvents) { $firstRowT = $t }
                $prevEvents = $lastEvents
                Write-Host ("  t={0,6:N1}s  rows={1}  events={2}" -f $t, $lastRows, $lastEvents)
            }
        }

        if ($proc.HasExited -and $null -eq $producerEndT) { $producerEndT = $t }
        if ($null -ne $producerEndT) {
            $idle = $t - $lastChangeT
            if ($lastEvents -gt $baseEvents -and $idle -ge $SettleSeconds) { break }
            if ($lastEvents -eq $baseEvents -and ($t - $producerEndT) -ge ($SettleSeconds * 2)) {
                Add-Check 'WARN' 'ingest' 'no new events reached Postgres after the producer finished'
                break
            }
        }
        if ($t -ge $TimeoutSeconds) { Add-Check 'WARN' 'ingest' "timeout after $TimeoutSeconds s"; break }
        Start-Sleep -Seconds $PollSeconds
    }
    $totalSeconds = $sw.Elapsed.TotalSeconds
    Stop-StatsCollector

    # Producer results
    $proc.WaitForExit()
    $prodText = ''
    foreach ($f in @($outFile, $errFile)) { if (Test-Path $f) { $prodText += (Get-Content $f -Raw) } }
    Write-Host ""
    Write-Host "Producer output:"
    Write-Host $prodText
    if ($proc.ExitCode -ne 0) { Add-Check 'FAIL' 'producer' "exit code $($proc.ExitCode)" }
    $mPub = [regex]::Match($prodText, 'Published\s+(\d+)')
    if ($mPub.Success) { $published = [int64]$mPub.Groups[1].Value }
    try { $producerSeconds = ($proc.ExitTime - $proc.StartTime).TotalSeconds } catch { $producerSeconds = $producerEndT }

    # Timeline metrics
    $delta = $lastEvents - $baseEvents
    if ($delta -gt 0) {
        $completeT = $lastChangeT
        foreach ($s in $samples) {
            $d = $s.Events - $baseEvents
            if ($null -eq $t50 -and $d -ge 0.5 * $delta) { $t50 = $s.T }
            if ($null -eq $t95 -and $d -ge 0.95 * $delta) { $t95 = $s.T }
        }
    }
}

# ---------------------------------------------------------------------------------------------
# [5] Post-run monitoring checks
# ---------------------------------------------------------------------------------------------
Write-Step '5' 'Monitoring checks'
if ($MonitoringOnly) { Sample-Stats }

# hot-stream stability during the run
$hotNow = (& docker inspect -f '{{.State.Status}}|{{.State.OOMKilled}}|{{.RestartCount}}' $hotId 2>$null) -split '\|'
if ($hotNow[0] -ne 'running') { Add-Check 'FAIL' 'hot-stream' "state=$($hotNow[0]) after the run" }
elseif ($hotNow[1] -eq 'true') { Add-Check 'FAIL' 'hot-stream' 'OOM-killed. Raise mem_limit / lower --driver-memory for hot-stream.' }
elseif ([int]$hotNow[2] -gt $hotRestartsAtStart) { Add-Check 'WARN' 'hot-stream' "restarted $([int]$hotNow[2] - $hotRestartsAtStart) time(s) during the run" }
else { Add-Check 'OK' 'hot-stream' 'no restarts / OOM during the run' }

# Kafka offsets (messages really written to the topic)
$kafkaDelta = $null
$kafkaAfter = Get-KafkaTopicOffset
if ($null -ne $kafkaBase -and $null -ne $kafkaAfter) { $kafkaDelta = [int64]($kafkaAfter - $kafkaBase) }
if (-not $MonitoringOnly -and $null -ne $kafkaDelta -and $null -ne $published) {
    if ($kafkaDelta -eq $published) { Add-Check 'OK' 'kafka-offsets' "topic grew by $kafkaDelta, equals records published" }
    else { Add-Check 'WARN' 'kafka-offsets' "topic grew by $kafkaDelta but producer reports $published" }
}

# Captured ratio
$capturedPct = $null
if (-not $MonitoringOnly -and $null -ne $published -and $published -gt 0) {
    $capturedPct = ($lastEvents - $baseEvents) * 100.0 / $published
    if ($capturedPct -ge 99) { Add-Check 'OK' 'captured-events' ("{0:N1} % of published records are in Postgres" -f $capturedPct) }
    else {
        # Is the gap explained by the watermark? Windows ending after (newest event time - watermark) are still open.
        $explained = $false
        $detail = ''
        $mMax = [regex]::Match($prodText, 'to\s+(\d{4}-\d{2}-\d{2}T[0-9:]+\+00:00)')
        $wEnd = Invoke-PsqlScalar 'SELECT extract(epoch from max(window_end)) FROM hot.traffic_minute_agg;'
        if ($mMax.Success -and $wEnd -match '^[0-9.]+$') {
            $maxEvent = [DateTimeOffset]::Parse($mMax.Groups[1].Value, $inv).ToUnixTimeSeconds()
            $wm = $maxEvent - ($WatermarkMinutes * 60)
            $we = [double]::Parse($wEnd, $inv)
            if ($we -le $wm -and $we -gt ($wm - 60)) {
                $explained = $true
                $weText = [DateTimeOffset]::FromUnixTimeSeconds([int64]$we).UtcDateTime.ToString('HH:mm:ss')
                $wmText = [DateTimeOffset]::FromUnixTimeSeconds([int64]$wm).UtcDateTime.ToString('HH:mm:ss')
                $detail = "newest written window ends $weText UTC, watermark is at $wmText UTC"
            }
        }
        if ($explained) {
            Add-Check 'OK' 'captured-events' ("{0:N1} % in Postgres; the rest sits in windows still open behind the {1}-minute watermark ({2})" -f $capturedPct, $WatermarkMinutes, $detail)
        } else {
            Add-Check 'WARN' 'captured-events' ("{0:N1} % in Postgres and the gap is NOT explained by the watermark: check hot-stream logs for dropped or failed batches." -f $capturedPct)
        }
    }
}

# Postgres write pattern
Start-Sleep -Seconds 2
$statAfter = Invoke-PsqlScalar $pgStatSql
$insDelta = $null; $updDelta = $null
if ($statAfter -match '^\d+\|\d+$') {
    $p = $statAfter -split '\|'
    $insDelta = [int64]$p[0] - $insBase
    $updDelta = [int64]$p[1] - $updBase
    Add-Check 'INFO' 'postgres-writes' "hot.traffic_minute_agg: $insDelta inserts, $updDelta updates during this run"
}

# Spark micro-batch stats from the log
$spark = $null
if (-not $MonitoringOnly) {
    $sinceSec = [int]($totalSeconds + 30)
    $logText = (& docker logs --since "${sinceSec}s" $hotId 2>&1 | Out-String)
    $spark = Get-SparkProgressStats $logText
    if ($spark) {
        Add-Check 'INFO' 'spark-batches' ("{0} micro-batch(es) with data, {1:N0} input rows, avg trigger {2:N0} ms, max {3:N0} ms, peak {4:N1} rows/s" -f $spark.Batches, $spark.InputRows, $spark.AvgTriggerMs, $spark.MaxTriggerMs, $spark.PeakRowsPerSec)
        if ($null -ne $spark.MaxTriggerMs -and $spark.MaxTriggerMs -gt ($SparkTriggerSeconds * 1000)) {
            Add-Check 'WARN' 'spark-keeps-up' ("slowest batch took {0:N0} ms, longer than the {1} s trigger: the stream falls behind at this load" -f $spark.MaxTriggerMs, $SparkTriggerSeconds)
        } else {
            Add-Check 'OK' 'spark-keeps-up' "all batches finished within the $SparkTriggerSeconds s trigger"
        }
    } else {
        Add-Check 'WARN' 'spark-batches' "no 'Streaming query made progress' lines found in hot-stream logs (progress logging may be off)"
    }
}

# Resource peaks
if ($peak.Count -gt 0) {
    Write-Host ""
    Write-Host "Peak resources during the run (docker stats samples):"
    $peakRows = $peak.Values | Sort-Object PeakMemMiB -Descending | ForEach-Object {
        [pscustomobject]@{
            Service    = $_.Service
            PeakCpuPct = Round2 $_.PeakCpuPct
            PeakMemMiB = Round2 $_.PeakMemMiB
            LimitMiB   = Round2 $_.LimitMiB
            MemPctOfLimit = if ($_.LimitMiB -gt 0) { Round2 ($_.PeakMemMiB * 100.0 / $_.LimitMiB) } else { $null }
        }
    }
    Write-Host (($peakRows | Format-Table -AutoSize | Out-String).TrimEnd())
    foreach ($r in $peakRows) {
        if ($null -ne $r.MemPctOfLimit -and $r.MemPctOfLimit -ge 85 -and $r.LimitMiB -lt 100000) {
            Add-Check 'WARN' "memory:$($r.Service)" "peak $($r.PeakMemMiB) MiB = $($r.MemPctOfLimit) % of its $($r.LimitMiB) MiB limit (OOM risk)"
        }
    }
}

# Grafana datasources
if ($GrafanaUser -and $GrafanaPassword) {
    $auth = @{ Authorization = 'Basic ' + [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("${GrafanaUser}:${GrafanaPassword}")) }
    $dsList = @(Expand-Items (Invoke-Api "$GrafanaUrl/api/datasources" $auth))
    if ($dsList.Count -eq 0 -or $null -eq $dsList[0]) {
        Add-Check 'WARN' 'grafana-datasources' 'could not list datasources (wrong GRAFANA_ADMIN_USER / PASSWORD?)'
    } else {
        foreach ($d in $dsList) {
            $h = Invoke-Api "$GrafanaUrl/api/datasources/uid/$($d.uid)/health" $auth 30
            if ($h -and $h.status -eq 'OK') { Add-Check 'OK' "grafana-datasource:$($d.name)" "$($d.type) healthy" }
            else { Add-Check 'WARN' "grafana-datasource:$($d.name)" "$($d.type) health check failed or unavailable" }
        }
    }
} else {
    Add-Check 'WARN' 'grafana-datasources' 'no Grafana credentials found (set GRAFANA_ADMIN_USER / GRAFANA_ADMIN_PASSWORD or pass -GrafanaUser / -GrafanaPassword)'
}

# ---------------------------------------------------------------------------------------------
# [6] Query latency benchmark (Postgres, server-side Execution Time)
# ---------------------------------------------------------------------------------------------
Write-Step '6' "Postgres query latency (median of $QueryRepeats runs, server-side)"
$benchQueries = [ordered]@{
    'count_all'        = 'SELECT count(*) FROM hot.traffic_minute_agg'
    'traffic_by_minute' = 'SELECT window_start, sum(traffic_bytes) FROM hot.traffic_minute_agg GROUP BY 1 ORDER BY 1'
    'top_countries'    = 'SELECT country, sum(traffic_bytes) AS b FROM hot.traffic_minute_agg GROUP BY 1 ORDER BY b DESC LIMIT 10'
    'top_services_rtt' = 'SELECT service_type, sum(event_count) AS n, sum(avg_rtt_ms * event_count) / nullif(sum(event_count), 0) AS rtt FROM hot.traffic_minute_agg GROUP BY 1 ORDER BY n DESC LIMIT 10'
    'last_5_minutes'   = "SELECT count(*) FROM hot.traffic_minute_agg WHERE window_start >= (SELECT max(window_start) - interval '5 minutes' FROM hot.traffic_minute_agg)"
}
$queryResults = @()
foreach ($name in $benchQueries.Keys) {
    $times = @()
    for ($i = 0; $i -lt $QueryRepeats; $i++) {
        $out = & docker compose exec -T postgres psql -U $PgUser -d $PgDb -t -A -c ("EXPLAIN (ANALYZE, TIMING OFF, SUMMARY ON) " + $benchQueries[$name]) 2>$null
        $m = [regex]::Match(($out | Out-String), 'Execution Time:\s*([0-9.]+)\s*ms')
        if ($m.Success) { $times += [double]::Parse($m.Groups[1].Value, $inv) }
    }
    if ($times.Count -gt 0) {
        $queryResults += [pscustomobject]@{
            Query    = $name
            MedianMs = Round2 (Get-Median $times)
            MaxMs    = Round2 (($times | Measure-Object -Maximum).Maximum)
            Runs     = $times.Count
        }
    } else {
        $queryResults += [pscustomobject]@{ Query = $name; MedianMs = $null; MaxMs = $null; Runs = 0 }
    }
}
Write-Host (($queryResults | Format-Table -AutoSize | Out-String).TrimEnd())
$tableSize = Invoke-PsqlScalar "SELECT pg_size_pretty(pg_total_relation_size('hot.traffic_minute_agg'));"
Write-Host "Table size (with indexes): $tableSize   (small tables give sub-millisecond results; use a larger -Limit for meaningful numbers)"

# ---------------------------------------------------------------------------------------------
# [7] Summary, files
# ---------------------------------------------------------------------------------------------
Write-Step '7' 'Benchmark summary'

$eventsAdded = $lastEvents - $baseEvents
$throughput = $null
if ($completeT -and $completeT -gt 0) { $throughput = $eventsAdded / $completeT }
$producerRate = $null
if ($published -and $producerSeconds -and $producerSeconds -gt 0) { $producerRate = $published / $producerSeconds }

$metrics = @(
    [pscustomobject]@{ Metric = 'Records published';             Value = $published;                  Unit = 'records' }
    [pscustomobject]@{ Metric = 'Producer duration (incl. container start)'; Value = Round2 $producerSeconds; Unit = 's' }
    [pscustomobject]@{ Metric = 'Producer rate';                 Value = Round2 $producerRate;        Unit = 'records/s' }
    [pscustomobject]@{ Metric = 'Events aggregated in Postgres'; Value = $eventsAdded;                Unit = 'events' }
    [pscustomobject]@{ Metric = 'Captured';                      Value = Round2 $capturedPct;         Unit = '%' }
    [pscustomobject]@{ Metric = 'Time to first row';             Value = Round2 $firstRowT;           Unit = 's from producer start' }
    [pscustomobject]@{ Metric = 'Time to 50 % of events';        Value = Round2 $t50;                 Unit = 's' }
    [pscustomobject]@{ Metric = 'Time to 95 % of events';        Value = Round2 $t95;                 Unit = 's' }
    [pscustomobject]@{ Metric = 'Time to completion';            Value = Round2 $completeT;           Unit = 's' }
    [pscustomobject]@{ Metric = 'End-to-end ingest throughput';  Value = Round2 $throughput;          Unit = 'events/s' }
)
if ($spark) {
    $metrics += [pscustomobject]@{ Metric = 'Spark batches with data';  Value = $spark.Batches;                    Unit = 'batches' }
    $metrics += [pscustomobject]@{ Metric = 'Spark avg trigger time';   Value = Round2 $spark.AvgTriggerMs;          Unit = 'ms' }
    $metrics += [pscustomobject]@{ Metric = 'Spark max trigger time';   Value = Round2 $spark.MaxTriggerMs;          Unit = 'ms' }
    $metrics += [pscustomobject]@{ Metric = 'Spark peak processed rate'; Value = Round2 $spark.PeakRowsPerSec;       Unit = 'rows/s' }
}
if ($null -ne $insDelta) {
    $metrics += [pscustomobject]@{ Metric = 'Postgres inserts / updates'; Value = "$insDelta / $updDelta"; Unit = 'rows' }
}
Write-Host (($metrics | Format-Table -AutoSize | Out-String).TrimEnd())

Write-Host ""
Write-Host "Checks:"
Write-Host (($script:Checks | Format-Table -AutoSize -Wrap | Out-String).TrimEnd())

# Files
$resultsDir = Join-Path $root 'benchmark\results'
New-Item -ItemType Directory -Force -Path $resultsDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$jsonPath = Join-Path $resultsDir "hot_path_$stamp.json"
$csvPath = Join-Path $resultsDir 'hot_path_results.csv'

$hotPeak = $peak['hot-stream']
$report = [ordered]@{
    timestamp   = (Get-Date).ToString('s')
    environment = [ordered]@{ dockerCpus = $dockerCpus; dockerMemGiB = $dockerMemGiB; limit = $Limit; cleanStart = [bool]$CleanStart; monitoringOnly = [bool]$MonitoringOnly }
    metrics     = $metrics
    spark       = $spark
    queries     = $queryResults
    peakResources = @($peak.Values)
    checks      = $script:Checks
    samples     = $samples
}
$report | ConvertTo-Json -Depth 6 | Set-Content -Path $jsonPath -Encoding UTF8

if (-not $MonitoringOnly) {
    $row = [pscustomobject][ordered]@{
        timestamp         = (Get-Date).ToString('s')
        limit             = $Limit
        clean_start       = [bool]$CleanStart
        docker_cpus       = $dockerCpus
        docker_mem_gib    = $dockerMemGiB
        published         = $published
        events_added      = $eventsAdded
        captured_pct      = Round2 $capturedPct
        producer_s        = Round2 $producerSeconds
        first_row_s       = Round2 $firstRowT
        t95_s             = Round2 $t95
        complete_s        = Round2 $completeT
        throughput_eps    = Round2 $throughput
        spark_batches     = if ($spark) { $spark.Batches } else { $null }
        spark_avg_trigger_ms = if ($spark) { Round2 $spark.AvgTriggerMs } else { $null }
        spark_max_trigger_ms = if ($spark) { Round2 $spark.MaxTriggerMs } else { $null }
        hot_stream_peak_mem_mib = if ($hotPeak) { Round2 $hotPeak.PeakMemMiB } else { $null }
        hot_stream_peak_cpu_pct = if ($hotPeak) { Round2 $hotPeak.PeakCpuPct } else { $null }
        pg_inserts        = $insDelta
        pg_updates        = $updDelta
    }
    $row | Export-Csv -Path $csvPath -Append -NoTypeInformation -Encoding UTF8
}

Write-Host ""
Write-Host "Results saved:"
Write-Host "  $jsonPath"
if (-not $MonitoringOnly) { Write-Host "  $csvPath  (one row per run; compare runs here)" }

# Markdown block for benchmark/README.md
if (-not $MonitoringOnly) {
    Write-Host ""
    Write-Host "Markdown summary (paste into benchmark/README.md):" -ForegroundColor Cyan
    Write-Host "| Limit | Docker CPU/RAM | Producer (s) | First row (s) | 95 % (s) | Complete (s) | Events/s | Captured % | Spark max trigger (ms) | hot-stream peak mem (MiB) |"
    Write-Host "|---|---|---|---|---|---|---|---|---|---|"
    Write-Host ("| {0} | {1} CPU / {2} GiB | {3} | {4} | {5} | {6} | {7} | {8} | {9} | {10} |" -f $Limit, $dockerCpus, $dockerMemGiB, (Round2 $producerSeconds), (Round2 $firstRowT), (Round2 $t95), (Round2 $completeT), (Round2 $throughput), (Round2 $capturedPct), $(if ($spark) { Round2 $spark.MaxTriggerMs } else { 'n/a' }), $(if ($hotPeak) { Round2 $hotPeak.PeakMemMiB } else { 'n/a' }))
}

Write-Host ""
Write-Host "Grafana: $GrafanaUrl  |  Prometheus: $PrometheusUrl  (use an absolute UTC time range matching the event dates in the data)"
Write-Host ""
if ($script:Failures -gt 0) {
    Write-Host "FINISHED WITH FAILURES ($($script:Failures) failure(s), $($script:Warnings) warning(s))." -ForegroundColor Red
    exit 1
}
Write-Host "FINISHED ($($script:Warnings) warning(s))." -ForegroundColor Green
exit 0