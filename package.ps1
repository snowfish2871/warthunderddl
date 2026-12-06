$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$App = Join-Path $Root 'build\app'
$Dist = Join-Path $Root 'dist'
$Version = '2.0.3'
$Name = 'WarThunderDDL_v' + $Version
$Stage = Join-Path $Dist $Name
if (-not (Test-Path $App)) { throw ('app folder not found: ' + $App) }
if (-not (Test-Path (Join-Path $App 'WarThunderDDL.exe'))) { throw 'build first: WarThunderDDL.exe missing' }
New-Item -ItemType Directory -Path $Dist -Force | Out-Null
if (Test-Path $Stage) { Remove-Item $Stage -Recurse -Force }
New-Item -ItemType Directory -Path $Stage -Force | Out-Null
$excludeDirs = @((Join-Path $App 'config'), (Join-Path $App 'exports'), (Join-Path $App 'cache'), (Join-Path $App 'assets\fonts'), '__pycache__')
$params = @($App, $Stage, '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/R:2', '/W:2', '/XD') + $excludeDirs
$params += @('/XF', '*.pdb', '*.log', 'start_*.txt', '*.pyc', '_test.*', '_debug.py')
& robocopy @params | Out-Null
if ($LASTEXITCODE -ge 8) { throw ('robocopy failed: ' + $LASTEXITCODE) }
Copy-Item (Join-Path $Root 'README.md') (Join-Path $Stage 'README.md') -Force
Copy-Item (Join-Path $Root 'LICENSE') (Join-Path $Stage 'LICENSE') -Force
New-Item -ItemType Directory -Path (Join-Path $Stage 'docs\screenshots') -Force | Out-Null
Copy-Item (Join-Path $Root 'docs\screenshots\*.png') (Join-Path $Stage 'docs\screenshots') -Force
$stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
Set-Content -Path (Join-Path $Stage 'version.txt') -Value @(('WarThunderDDL ' + $Version), ('Built: ' + $stamp)) -Encoding UTF8
$zip = Join-Path $Dist ($Name + '.zip')
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path $Stage -DestinationPath $zip -CompressionLevel Optimal
$bytes = (Get-Item $zip).Length
$hash = (Get-FileHash $zip -Algorithm SHA256).Hash
$files = (Get-ChildItem $Stage -Recurse -File | Measure-Object).Count
$sizeMb = [math]::Round($bytes / 1MB, 2)
Write-Output ('ZIP: ' + $zip)
Write-Output ('FILES: ' + $files)
Write-Output ('SIZE: ' + $bytes + ' bytes (' + $sizeMb + ' MB)')
Write-Output ('SHA256: ' + $hash)