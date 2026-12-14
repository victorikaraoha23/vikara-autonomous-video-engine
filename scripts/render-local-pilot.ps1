param(
  [string]$Output = ".\renders\pilot.mp4"
)

$ErrorActionPreference = "Stop"

if (-not $env:OPENMONTAGE_API_TOKEN -or $env:OPENMONTAGE_API_TOKEN.Length -lt 32) {
  throw "Set OPENMONTAGE_API_TOKEN to a random secret of at least 32 characters first."
}

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

foreach ($binary in @("blender", "ffmpeg", "ffprobe", "node", "npm", "python")) {
  if (-not (Get-Command $binary -ErrorAction SilentlyContinue)) {
    throw "Required executable not found on PATH: $binary"
  }
}

$env:RENDERER_DIR = Join-Path $root "renderer"
$server = Start-Process -FilePath "python" -ArgumentList "-m", "uvicorn", "openmontage.api:app", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory $root -PassThru -WindowStyle Hidden

try {
  $ready = $false
  for ($i = 0; $i -lt 30; $i++) {
    try {
      Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 2 | Out-Null
      $ready = $true
      break
    } catch {
      Start-Sleep -Seconds 1
    }
  }
  if (-not $ready) { throw "OpenMontage API did not become ready." }

  $spec = Get-Content (Join-Path $root "examples\pilot.json") -Raw
  $headers = @{ Authorization = "Bearer $env:OPENMONTAGE_API_TOKEN" }
  $accepted = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/v1/jobs" -Headers $headers -ContentType "application/json" -Body $spec
  $jobId = $accepted.job_id

  do {
    Start-Sleep -Seconds 2
    $job = Invoke-RestMethod -Uri "http://127.0.0.1:8000/v1/jobs/$jobId" -Headers $headers
    Write-Host ("Render status: {0} ({1:P0})" -f $job.status, $job.progress)
  } while ($job.status -in @("queued", "rendering"))

  if ($job.status -ne "succeeded") {
    throw "Render failed: $($job.error_code) $($job.error_message)"
  }

  $destination = Join-Path $root $Output
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $destination) | Out-Null
  Invoke-WebRequest -Uri "http://127.0.0.1:8000/v1/jobs/$jobId/artifact" -Headers $headers -OutFile $destination
  Write-Host "Pilot render saved to $destination"
}
finally {
  if ($server -and -not $server.HasExited) {
    Stop-Process -Id $server.Id -Force
  }
}
