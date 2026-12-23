param(
    [ValidateSet("local", "pwd")]
    [string]$Mode = "local",
    [string]$StackName = "gavist5g",
    [int]$ScaleWorkers = 2,
    [switch]$TearDown
)

$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if ($TearDown) {
    Write-Host "Removing Docker Swarm stack '$StackName'..."
    docker stack rm $StackName
    exit $LASTEXITCODE
}

# Load .env.credentials into current process environment for stack substitution
if (Test-Path ".\.env.credentials") {
    Get-Content ".\.env.credentials" | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
            $parts = $line -split "=", 2
            [System.Environment]::SetEnvironmentVariable($parts[0].Trim(), $parts[1].Trim(), "Process")
        }
    }
}

$swarmState = (docker info --format "{{.Swarm.LocalNodeState}}" 2>$null)
if ($swarmState -ne "active") {
    Write-Host "Docker Swarm is not active ($swarmState). Initializing single-node manager..."
    docker swarm init
    if ($LASTEXITCODE -ne 0) {
        throw "docker swarm init failed. If your machine has multiple IPs, run: docker swarm init --advertise-addr <LAN_IP>"
    }
}

$stackFile = if ($Mode -eq "pwd") { "docker-stack-pwd.yml" } else { "docker-stack.yml" }
Write-Host "Deploying stack '$StackName' from '$stackFile' (mode=$Mode)..."
docker stack deploy -c $stackFile $StackName
if ($LASTEXITCODE -ne 0) {
    throw "docker stack deploy failed with exit code $LASTEXITCODE"
}

if ($ScaleWorkers -ge 1) {
    Write-Host "Scaling ${StackName}_spark-worker to $ScaleWorkers replicas..."
    docker service scale "${StackName}_spark-worker=$ScaleWorkers"
}

Write-Host "`n=== SWARM NODES ==="
docker node ls
Write-Host "`n=== SWARM SERVICES ==="
docker service ls
