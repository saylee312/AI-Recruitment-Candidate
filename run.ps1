$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $root "backend"
$envFile = Join-Path $backend ".env"
$port = if ($env:PORT) { $env:PORT } else { "8000" }

if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $backend ".env.example") $envFile
    Write-Host "Created backend\.env. Add your Groq and MongoDB Atlas credentials there."
}

Push-Location $backend
try {
    python -m uvicorn app.main:app --host 127.0.0.1 --port $port
    if ($LASTEXITCODE -ne 0) {
        throw "The API server exited with code $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}
