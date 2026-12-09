@echo off
setlocal
set "ROOT=c:\proyectos_python\Mods_Minecraft"
cd /d "%ROOT%"

powershell -NoProfile -Command "try { $c = New-Object System.Net.Sockets.TcpClient; $ar = $c.BeginConnect('127.0.0.1', 8080, $null, $null); if ($ar.AsyncWaitHandle.WaitOne(800, $false) -and $c.Connected) { $c.Close(); exit 0 } else { $c.Close(); exit 1 } } catch { exit 1 }"
if %ERRORLEVEL%==0 (
    echo [S.P.A.R.K.Y.] Qwen 4 ya esta activo en 127.0.0.1:8080. Reutilizando servidor existente...
    where wt >nul 2>&1
    if %ERRORLEVEL%==0 (
        start "" wt -w sparky-mc new-tab --title "Sparky MC Brain" -d "%ROOT%" powershell -NoExit -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\scripts\start_sparky_brain.ps1"
    ) else (
        start "Sparky MC Brain" /D "%ROOT%" powershell -NoExit -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\scripts\start_sparky_brain.ps1"
    )
) else (
    echo [S.P.A.R.K.Y.] Iniciando Qwen 4 + Cerebro Sparky MC...
    where wt >nul 2>&1
    if %ERRORLEVEL%==0 (
        start "" wt -w sparky-mc ^
            new-tab --title "Sparky Qwen 4" -d "%ROOT%" powershell -NoExit -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\scripts\start_qwen4_sparky.ps1" ; ^
            new-tab --title "Sparky MC Brain" -d "%ROOT%" powershell -NoExit -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\scripts\start_sparky_brain.ps1"
    ) else (
        start "Sparky Qwen 4" /D "%ROOT%" powershell -NoExit -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\scripts\start_qwen4_sparky.ps1"
        start "Sparky MC Brain" /D "%ROOT%" powershell -NoExit -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\scripts\start_sparky_brain.ps1"
    )
)
endlocal
