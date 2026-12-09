$ErrorActionPreference = 'Stop'

$jdk25 = "C:\Program Files\Eclipse Adoptium\jdk-25.0.5.10002-hotspot"
if (-not (Test-Path (Join-Path $jdk25 "bin\java.exe"))) {
  throw "JDK 25 no encontrado en $jdk25"
}

$env:JAVA_HOME = $jdk25
$env:PATH = "$jdk25\bin;$env:PATH"

$projectDir = "c:\proyectos_python\Mods_Minecraft\sparky-mc"
$prismModsDir = Join-Path $env:APPDATA "PrismLauncher\instances\Minecraft 26.3\minecraft\mods"

Push-Location $projectDir
try {
  & ".\gradlew.bat" build --no-daemon
  if ($LASTEXITCODE -ne 0) {
    throw "Fallo la compilacion Gradle (exit=$LASTEXITCODE)"
  }
} finally {
  Pop-Location
}

$builtJar = Get-ChildItem (Join-Path $projectDir "build\libs") -Filter "sparky-mc-*.jar" |
  Where-Object { $_.Name -notlike "*-sources.jar" } |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 1

if (-not $builtJar) {
  throw "No se encontro el JAR compilado en build\libs"
}

New-Item -ItemType Directory -Path $prismModsDir -Force | Out-Null
$oldJars = Get-ChildItem $prismModsDir -Filter "sparky-mc-*.jar"
$locked = $false
foreach ($old in $oldJars) {
  try {
    $fs = [System.IO.File]::Open($old.FullName, 'Open', 'ReadWrite', 'None')
    $fs.Close()
  } catch {
    $locked = $true
  }
}

if ($locked) {
  Write-Output "BUILT_JAR=$($builtJar.FullName)"
  Write-Output "DEPLOY_PENDING_CLOSE_MC=True"
  exit 0
}

$oldJars | Remove-Item -Force
$destJar = Join-Path $prismModsDir $builtJar.Name
Copy-Item -Path $builtJar.FullName -Destination $destJar -Force

Write-Output "DEPLOYED_JAR=$destJar"
Write-Output "DEPLOYED_SIZE=$($builtJar.Length)"
Write-Output "DEPLOY_PENDING_CLOSE_MC=False"
