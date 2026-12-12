param(
  [Parameter(Mandatory=$true)][string]$Src,
  [Parameter(Mandatory=$true)][string]$Out,
  [string]$Work = "",
  [int]$Dpi = 240,
  [int]$Quality = 93,
  [switch]$KeepWork
)

$ErrorActionPreference = "Stop"
$skill = Split-Path -Parent $PSScriptRoot
$scripts = Join-Path $skill "scripts"

# --- python: prefer the bundled codex runtime, fall back to PATH ---
$py = Join-Path $env:USERPROFILE ".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if (-not (Test-Path $py)) {
  $cmd = Get-Command python -ErrorAction SilentlyContinue
  if (-not $cmd) { throw "python not found (no bundled runtime, not on PATH)" }
  $py = $cmd.Source
}

$Src = (Resolve-Path -LiteralPath $Src).Path
if (-not $Work) {
  $Work = Join-Path ([System.IO.Path]::GetTempPath()) ("picture2pdf_" + [guid]::NewGuid().ToString("N").Substring(0,8))
}
New-Item -ItemType Directory -Force -Path $Work | Out-Null
$slides = Join-Path $Work "slides"
$clean  = Join-Path $Work "clean"

$sw = [System.Diagnostics.Stopwatch]::StartNew()
Write-Host "1/3 rectify  -> $slides"
& $py (Join-Path $scripts "warp.py") --all --src $Src --out $slides
if ($LASTEXITCODE -ne 0) { throw "warp.py failed ($LASTEXITCODE)" }

Write-Host "2/3 de-cast  -> $clean"
& $py (Join-Path $scripts "clean.py") $slides $clean
if ($LASTEXITCODE -ne 0) { throw "clean.py failed ($LASTEXITCODE)" }

Write-Host "3/3 pdf      -> $Out"
& $py (Join-Path $scripts "make_pdf.py") $clean $Out --dpi $Dpi --quality $Quality
if ($LASTEXITCODE -ne 0) { throw "make_pdf.py failed ($LASTEXITCODE)" }

$sw.Stop()
Write-Host ("done in {0:N1}s" -f $sw.Elapsed.TotalSeconds)

if (-not $KeepWork) {
  $gone = $false
  for ($i = 0; $i -lt 5 -and -not $gone; $i++) {
    try {
      [System.IO.Directory]::Delete($Work, $true)
      $gone = $true
    } catch {
      Start-Sleep -Milliseconds 400
    }
  }
  if (-not $gone) { Write-Warning "could not remove scratch dir $Work - delete it manually" }
  else { Write-Host "scratch cleaned: $Work" }
}
