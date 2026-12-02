param(
    [switch]$Watch,
    [switch]$LowRam,
    [int]$IntervalSeconds = 60
)

$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

$pythonExe = if (Test-Path ".\.venv\Scripts\python.exe") { ".\.venv\Scripts\python.exe" } else { "python" }

function Invoke-ColdAndML {
    if ($LowRam) {
        Write-Host "[$(Get-Date -Format 'HH:mm:ss')] 1/3 Đảm bảo Doris và RustFS đang sẵn sàng..."
        docker compose up -d --wait doris-fe doris-be rustfs
        if ($LASTEXITCODE -ne 0) {
            throw "Không thể khởi động Doris/RustFS."
        }

        Write-Host "[$(Get-Date -Format 'HH:mm:ss')] 2/3 Đang chạy Spark cold-batch chế độ tiết kiệm RAM (local[1])..."
        docker compose --profile jobs run --no-deps --rm -T cold-batch `
            /opt/spark/bin/spark-submit `
            --master "local[1]" `
            --driver-memory 512m `
            /opt/spark-apps/cold/batch_to_warehouse.py
        if ($LASTEXITCODE -ne 0) {
            throw "Job cold-batch thất bại với mã lỗi $LASTEXITCODE"
        }

        Write-Host "[$(Get-Date -Format 'HH:mm:ss')] 3/3 Đang chạy mô hình Hybrid HDBSCAN + RF..."
    } else {
        Write-Host "[$(Get-Date -Format 'HH:mm:ss')] 1/2 Đang chạy Spark cold-batch (RustFS -> Doris)..."
        docker compose --profile jobs run --use-aliases --rm cold-batch
        if ($LASTEXITCODE -ne 0) {
            throw "Job cold-batch thất bại với mã lỗi $LASTEXITCODE"
        }

        Write-Host "[$(Get-Date -Format 'HH:mm:ss')] 2/2 Đang chạy mô hình Hybrid HDBSCAN + RF..."
    }

    & $pythonExe .\scripts\run_cold_ml.py
    if ($LASTEXITCODE -ne 0) {
        throw "Script run_cold_ml.py thất bại với mã lỗi $LASTEXITCODE"
    }
}

if ($Watch) {
    Write-Host "Bật chế độ tự động kiểm tra và cập nhật mỗi $IntervalSeconds giây (Nhấn Ctrl+C để dừng)..."
    while ($true) {
        try {
            Invoke-ColdAndML
        } catch {
            Write-Warning $_
        }
        Start-Sleep -Seconds $IntervalSeconds
    }
} else {
    Invoke-ColdAndML
}
