# Quick command runner cho Windows. Thay vì nhớ đường dẫn dài, gõ:
#   ./tasks.ps1 <command>
#
# Ví dụ:
#   ./tasks.ps1 install           # Cài dependencies (runtime + dev)
#   ./tasks.ps1 test              # Chạy toàn bộ pytest
#   ./tasks.ps1 test-phase1       # Smoke test Phase 1
#   ./tasks.ps1 test-phase2       # Integration Phase 2 (Piper)
#   ./tasks.ps1 test-phase4       # E2E Phase 4 (cache + monitor + quality)
#   ./tasks.ps1 test-phase5       # Subtitle detection benchmark (VSF vs heuristic)
#   ./tasks.ps1 test-phase5-ocr   # Whisper+OCR cross-check E2E
#   ./tasks.ps1 test-phase5-typo  # TypoFixer ↔ translator integration
#   ./tasks.ps1 test-phase5-dedup # SRTDeduplicator integration
#   ./tasks.ps1 test-phase5-all   # Full Phase 5 pipeline integration E2E
#   ./tasks.ps1 bench-gpu         # Benchmark GPU / VRAM
#   ./tasks.ps1 bench-tts         # Benchmark Piper vs gTTS
#   ./tasks.ps1 dl-piper          # Tải 4 Piper Vietnamese models (~240 MB)
#   ./tasks.ps1 run <URL>         # Chạy full pipeline trên URL (có --voice, --skip-translate)
#   ./tasks.ps1 lint              # ruff check
#   ./tasks.ps1 fmt               # ruff format + fix
#   ./tasks.ps1 api               # chạy FastAPI dev server
#   ./tasks.ps1 clean-cache       # xóa __pycache__
param(
    [Parameter(Position = 0)]
    [string]$Task = "help",
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Rest
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Definition
Set-Location $Root

$PY = Join-Path $Root "venv\Scripts\python.exe"
if (-not (Test-Path $PY)) {
    Write-Error "Python venv not found at $PY. Run: python -m venv venv"
    exit 1
}

function Invoke-Py([string[]]$ScriptArgs) {
    & $PY @ScriptArgs
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

switch ($Task) {
    "help" {
        Write-Host "Bankme Tool - available tasks:`n" -ForegroundColor Cyan
        Get-Content $PSCommandPath | Select-String -Pattern "^#\s+\./tasks\.ps1"
        Write-Host ""
    }

    "install"        { Invoke-Py @("-m", "pip", "install", "-r", "requirements-dev.txt") }
    "install-prod"   { Invoke-Py @("-m", "pip", "install", "-r", "requirements.txt") }

    "test"           { Invoke-Py @("-m", "pytest", "-v") }
    "test-unit"      { Invoke-Py @("-m", "pytest", "tests/unit", "-v") }
    "test-phase1"    { Invoke-Py @("tests/integration/verify_phase1.py") }
    "test-phase2"    { Invoke-Py @("tests/integration/test_piper_integration.py") }
    "test-piper-reg" { Invoke-Py @("tests/integration/test_phase2_regression.py") }
    "test-phase4"    { Invoke-Py @("tests/integration/test_phase4_e2e.py") }
    "test-phase5"    { Invoke-Py @("tests/integration/test_phase5_subtitle_detection.py") }
    "test-phase5-ocr" { Invoke-Py @("tests/integration/test_phase5_cross_check.py") }
    "test-phase5-typo" { Invoke-Py @("tests/integration/test_phase5_typo_fix.py") }
    "test-phase5-dedup" { Invoke-Py @("tests/integration/test_phase5_dedup.py") }
    "test-phase5-all"  { Invoke-Py @("tests/integration/test_phase5_pipeline.py") }

    "bench-gpu"      { Invoke-Py @("scripts/benchmark_gpu.py") }
    "bench-tts"      { Invoke-Py @("scripts/benchmark_tts.py") }

    "dl-piper"       { Invoke-Py @("scripts/download_piper_models.py") }

    "run" {
        # Run full pipeline: ./tasks.ps1 run "https://..."
        if ($Rest.Count -eq 0) {
            Write-Error "Usage: ./tasks.ps1 run <URL> [--voice male] [--skip-translate]"
            exit 1
        }
        Invoke-Py (@("run_full.py") + $Rest)
    }

    "lint"           { Invoke-Py @("-m", "ruff", "check", ".") }
    "fmt"            { Invoke-Py @("-m", "ruff", "check", "--fix", "."); Invoke-Py @("-m", "ruff", "format", ".") }
    "typecheck"      { Invoke-Py @("-m", "mypy", "src", "config") }

    "api"            { Invoke-Py @("-m", "uvicorn", "src.main:app", "--reload") }
    "worker"         { Invoke-Py @("-m", "celery", "-A", "src.celery_app", "worker", "--loglevel=info") }

    "clean-cache" {
        Get-ChildItem -Path . -Include "__pycache__" -Directory -Recurse -Force -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -notmatch "\\venv\\" } |
            Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
        Get-ChildItem -Path . -Include "*.pyc" -Recurse -Force -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -notmatch "\\venv\\" } |
            Remove-Item -Force -ErrorAction SilentlyContinue
        Write-Host "Cleaned __pycache__ and *.pyc" -ForegroundColor Green
    }

    default {
        Write-Error "Unknown task: $Task. Run './tasks.ps1 help' to see available tasks."
        exit 1
    }
}
