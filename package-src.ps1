$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Dist = Join-Path $Root 'dist'
$Version = '2.0.3'
$Name = 'WarThunderDDL_v' + $Version + '_src'
$Stage = Join-Path $Dist $Name
if (-not (Test-Path (Join-Path $Root 'WarThunderDDL.sln'))) { throw 'WarThunderDDL.sln missing' }
New-Item -ItemType Directory -Path $Dist -Force | Out-Null
if (Test-Path $Stage) { Remove-Item $Stage -Recurse -Force }
New-Item -ItemType Directory -Path $Stage -Force | Out-Null
$excludeDirs = @(
  (Join-Path $Root 'build'),
  (Join-Path $Root 'dist'),
  (Join-Path $Root 'cache_test'),
  (Join-Path $Root 'test_cli'),
  (Join-Path $Root 'test_host'),
  (Join-Path $Root 'test_json'),
  (Join-Path $Root 'test_wv2'),
  (Join-Path $Root '.vs'),
  (Join-Path $Root 'tools\python'),
  (Join-Path $Root 'tools\inject'),
  (Join-Path $Root 'setup\Debug'),
  (Join-Path $Root 'setup\Release'),
  'bin', 'obj', '__pycache__'
)
$params = @($Root, $Stage, '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/R:2', '/W:2', '/XD') + $excludeDirs
$params += @('/XF', '*.pdb', '*.log', 'start_*.txt', '*.pyc', '_test.*', '_debug.py', '*.user', '*.suo', '*.zip')
& robocopy @params | Out-Null
if ($LASTEXITCODE -ge 8) { throw ('robocopy failed: ' + $LASTEXITCODE) }
$stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
Set-Content -Path (Join-Path $Stage 'SOURCE_INFO.txt') -Value @(
  ('WarThunderDDL ' + $Version + ' - source package'),
  ('Generated: ' + $stamp),
  'Open WarThunderDDL.sln in Visual Studio and press F5 (WarThunderDDL.Host is the startup project).',
  'This package contains source and third-party managed dependencies only.',
  'Not included: build output, dist, test projects, tools/python runtime, tools/inject binaries.'
) -Encoding UTF8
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
