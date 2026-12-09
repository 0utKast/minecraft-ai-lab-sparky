$ErrorActionPreference = "Stop"
Set-Location "c:\proyectos_python\Mods_Minecraft"

$env:SPARKY_PREFER_QWEN4 = "1"
$pythonExe = "C:\proyectos_python\NMS_Chispa\.venv\Scripts\python.exe"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  S.P.A.R.K.Y. Minecraft Brain - Qwen 4 + Voz Kokoro ES" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Motor principal : Qwen4-35B-A3B (http://127.0.0.1:8080)"
Write-Host "  Respaldo auto   : Ollama qwen2.5:7b (si 8080 se cierra)"
Write-Host "  Motor de voz    : Kokoro ONNX (ef_dora, espanol)"
Write-Host "  Endpoint mod    : http://127.0.0.1:8765"
Write-Host "------------------------------------------------------------"

$ready = $false
for ($i = 0; $i -lt 20; $i++) {
    try {
        $resp = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:8080/health" -TimeoutSec 1
        if ($resp.StatusCode -eq 200) {
            $ready = $true
            break
        }
    } catch {
        if ($i -eq 0) {
            Write-Host "Esperando a que Qwen 4 termine de cargar..." -ForegroundColor Yellow
        }
    }
    Start-Sleep -Seconds 1
}

if ($ready) {
    Write-Host "Qwen 4 detectado y listo en http://127.0.0.1:8080." -ForegroundColor Green
} else {
    Write-Host "Aviso: Qwen 4 aun no respondio en 20s; arrancando con respaldo Ollama y reintentando Qwen 4 en cada mensaje." -ForegroundColor Yellow
}

& $pythonExe -m uvicorn sparky_brain.server:app --host 127.0.0.1 --port 8765
