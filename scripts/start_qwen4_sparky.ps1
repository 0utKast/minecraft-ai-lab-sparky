<#
.SYNOPSIS
Arranca llama-server.exe localmente con Qwen4-35B-A3B optimizado para convivir con Minecraft.
#>
param(
    [int]$ContextSize = 8192,
    [int]$Port = 8080,
    [int]$NCpuMoe = 28,
    [string]$BindHost = "127.0.0.1"
)

$ErrorActionPreference = "Stop"

$llamaExe = "C:\tools\llama.cpp\llama-server.exe"
$modelPath = "C:\models\qwen4\UD-IQ3_XXS\Qwen4-35B-A3B-UD-IQ3_XXS-00001-of-00002.gguf"

if (-not (Test-Path $llamaExe)) { throw "No existe $llamaExe" }
if (-not (Test-Path $modelPath)) { throw "No existe $modelPath" }

$argsList = @(
    "-m", $modelPath,
    "-c", "$ContextSize",
    "-np", "1",
    "-ngl", "99",
    "--n-cpu-moe", "$NCpuMoe",
    "--load-mode", "mmap",
    "--lazy-mode", "on",
    "-ot", "per_layer_token_embd=CPU",
    "--flash-attn", "on",
    "--jinja",
    "--reasoning-format", "deepseek",
    "--host", $BindHost,
    "--port", "$Port"
)

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Qwen 4 (Qwen4-35B-A3B) para S.P.A.R.K.Y. Minecraft" -ForegroundColor Cyan
Write-Host "  Puerto: http://${BindHost}:${Port} (ctx=$ContextSize, sin mmproj)" -ForegroundColor Gray
Write-Host "============================================================" -ForegroundColor Cyan
& $llamaExe @argsList
