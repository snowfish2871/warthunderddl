$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$App = Join-Path $Root 'build\app'
$Dist = Join-Path $Root 'dist'
$Setup = Join-Path $Root 'setup\WarThunderDDL.Setup.vdproj'
$Version = '2.0.3'
$Name = 'WarThunderDDL_v' + $Version
$Msi = Join-Path $Dist ($Name + '.msi')

if (-not (Test-Path $App)) { throw ('app folder not found: ' + $App) }
if (-not (Test-Path (Join-Path $App 'WarThunderDDL.exe'))) { throw 'build first: WarThunderDDL.exe missing' }
if (-not (Test-Path $Setup)) { throw ('setup project not found: ' + $Setup) }

New-Item -ItemType Directory -Path $Dist -Force | Out-Null

# 安装包会读取 build/app 中的文档与版本信息，先同步最新副本。
Copy-Item (Join-Path $Root 'README.md') (Join-Path $App 'README.md') -Force
Copy-Item (Join-Path $Root 'LICENSE') (Join-Path $App 'LICENSE') -Force
$Shots = Join-Path $App 'docs\screenshots'
New-Item -ItemType Directory -Path $Shots -Force | Out-Null
Copy-Item (Join-Path $Root 'docs\screenshots\*.png') $Shots -Force
$stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
Set-Content -Path (Join-Path $App 'version.txt') -Value @(('WarThunderDDL ' + $Version), ('Built: ' + $stamp)) -Encoding UTF8

if (Test-Path $Msi) { Remove-Item $Msi -Force }
$bootstrapper = Join-Path $Dist 'setup.exe'
if (Test-Path $bootstrapper) { Remove-Item $bootstrapper -Force }

$devenv = 'C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\devenv.com'
if (-not (Test-Path $devenv)) {
    $vswhere = 'C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe'
    if (Test-Path $vswhere) {
        $vs = & $vswhere -latest -products * -requires Microsoft.Component.MSBuild -property installationPath
        if ($vs) { $devenv = Join-Path $vs 'Common7\IDE\devenv.com' }
    }
}
if (-not (Test-Path $devenv)) { throw 'devenv.com not found; install Visual Studio with Visual Studio Installer Projects' }

& $devenv $Setup /Build Release /Out (Join-Path $Root 'build\package_msi.log')
if ($LASTEXITCODE -ne 0) { throw ('MSI build failed: ' + $LASTEXITCODE) }
if (-not (Test-Path $Msi)) { throw ('MSI not found: ' + $Msi) }

$bytes = (Get-Item $Msi).Length
$hash = (Get-FileHash $Msi -Algorithm SHA256).Hash
$sizeMb = [math]::Round($bytes / 1MB, 2)
Write-Output ('MSI: ' + $Msi)
Write-Output ('SIZE: ' + $bytes + ' bytes (' + $sizeMb + ' MB)')
Write-Output ('SHA256: ' + $hash)
