#!/usr/bin/env pwsh
<#
.SYNOPSIS
    Запуск локального llama-server с GigaChat 4 37B-A4B (GGUF).

.DESCRIPTION
    GigaChat 4 использует архитектуру GatedDeltaNet + DSA, которой пока нет
    в движке Ollama, поэтому модель поднимается llama.cpp-сервером.
    Сервер отдаёт OpenAI-совместимый API: http://127.0.0.1:<Port>/v1

    ВАЖНО ПРО ПАМЯТЬ: Q4_K_M весит 23.3 ГБ. На машине с 16 ГБ RAM и 8 ГБ VRAM
    модель целиком в память не влезает — часть весов подгружается с диска (mmap).
    Поэтому контекст по умолчанию маленький (4096), чтобы KV-кэш не съел остаток.

.EXAMPLE
    .\scripts\serve_llm.ps1
    .\scripts\serve_llm.ps1 -Context 2048 -Port 8080
    .\scripts\serve_llm.ps1 -ModelPath D:\models\GigaChat4-37B-A4B-Q4_K_M.gguf
#>
[CmdletBinding()]
param(
    [string]$ModelPath = "models\gguf\GigaChat4-37B-A4B-Q4_K_M.gguf",
    [string]$ServerPath = "vendor\llama.cpp\build\bin\Release\llama-server.exe",
    [string]$Alias = "gigachat4",
    [int]$Port = 8080,
    [int]$Context = 4096,
    [int]$GpuLayers = 99,
    [switch]$Reasoning
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot

$model = if ([System.IO.Path]::IsPathRooted($ModelPath)) { $ModelPath } else { Join-Path $projectRoot $ModelPath }
$server = if ([System.IO.Path]::IsPathRooted($ServerPath)) { $ServerPath } else { Join-Path $projectRoot $ServerPath }

if (-not (Test-Path $model)) {
    Write-Host "Не найден GGUF: $model" -ForegroundColor Red
    Write-Host ""
    Write-Host "Скачать (один раз, нужна сеть):"
    Write-Host '  pip install -U huggingface_hub'
    Write-Host '  hf download ai-sage/GigaChat4-37B-A4B-GGUF `'
    Write-Host '     --include "GigaChat4-37B-A4B-Q4_K_M/*.gguf" --local-dir .\models\gguf'
    exit 1
}

if (-not (Test-Path $server)) {
    Write-Host "Не найден llama-server: $server" -ForegroundColor Red
    Write-Host ""
    Write-Host "Собрать (нужны CUDA-тулчейн и CMake):"
    Write-Host '  git clone https://github.com/ggml-org/llama.cpp.git vendor\llama.cpp'
    Write-Host '  cd vendor\llama.cpp'
    Write-Host '  git fetch origin pull/32767/head:pr-32767'
    Write-Host '  git checkout pr-32767'
    Write-Host '  cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DLLAMA_USE_PREBUILT_UI=OFF'
    Write-Host '  cmake --build build --config Release --parallel --target llama-server'
    exit 1
}

$reasoningValue = if ($Reasoning) { "true" } else { "false" }
Write-Host "Модель : $model" -ForegroundColor Cyan
Write-Host "Сервер : $server" -ForegroundColor Cyan
Write-Host "Порт   : $Port, контекст: $Context, GPU-слоёв: $GpuLayers, reasoning: $reasoningValue" -ForegroundColor Cyan
Write-Host ""
Write-Host "Совет: если сервер падает с out-of-memory — уменьши -Context до 2048" -ForegroundColor Yellow
Write-Host "       и/или -GpuLayers до 20-30 (часть слоёв останется на CPU)." -ForegroundColor Yellow
Write-Host ""

$arguments = @(
    "-m", "`"$model`"",
    "--alias", $Alias,
    "-c", "$Context",
    "-ngl", "$GpuLayers",
    "--fit", "off",
    "-fa", "on",
    "-ctk", "q8_0",
    "-ctv", "q8_0",
    "--jinja",
    "--reasoning-format", "deepseek",
    "--host", "127.0.0.1",
    "--port", "$Port"
)

Write-Host "Команда: $server $($arguments -join ' ')" -ForegroundColor DarkGray
& $server @arguments
