$ErrorActionPreference = 'Stop'

$projectDir = "c:\proyectos_python\Mods_Minecraft\sparky-mc"
$prismModsDir = Join-Path $env:APPDATA "PrismLauncher\instances\Minecraft 26.3\minecraft\mods"

$builtJar = Get-ChildItem (Join-Path $projectDir "build\libs") -Filter "sparky-mc-*.jar" |
  Where-Object { $_.Name -notlike "*-sources.jar" } |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 1

if (-not $builtJar) {
  throw "No se encontro el JAR compilado en build\libs"
}

Get-ChildItem $prismModsDir -Filter "sparky-mc-*.jar" | Remove-Item -Force
$destJar = Join-Path $prismModsDir $builtJar.Name
Copy-Item -Path $builtJar.FullName -Destination $destJar -Force
Write-Output "DEPLOYED_JAR=$destJar"
Write-Output "DEPLOYED_SIZE=$($builtJar.Length)"
