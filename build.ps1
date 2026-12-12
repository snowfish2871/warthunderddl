#requires -Version 5.1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$msbuild = "C:\Program Files\Microsoft Visual Studio\18\Community\MSBuild\Current\Bin\MSBuild.exe"
$webview = Join-Path $root "third_party\webview2"
Write-Host "[1/5] Building C++/CLI core ..." -ForegroundColor Cyan
& $msbuild "$root\WarThunderDDL.Core\WarThunderDDL.Core.vcxproj" /p:Configuration=Release /p:Platform=x64 /v:m /nologo
if ($LASTEXITCODE -ne 0) { throw "core build failed" }

Write-Host "[2/5] Building C# host ..." -ForegroundColor Cyan
& dotnet build "$root\WarThunderDDL.Host\WarThunderDDL.Host.csproj" -c Release -v m --nologo
if ($LASTEXITCODE -ne 0) { throw "host build failed" }

Write-Host "[3/5] Staging runtime ..." -ForegroundColor Cyan
$app = Join-Path $root "build\app"
New-Item -ItemType Directory -Force -Path $app | Out-Null
Copy-Item "$root\build\core\*" $app -Recurse -Force
Copy-Item (Join-Path $webview "WebView2Loader.dll") $app -Force

Write-Host "[4/5] Staging assets / backend / tools ..." -ForegroundColor Cyan
foreach ($dir in @("assets", "backend")) {
    $src = Join-Path $root $dir
    $dst = Join-Path $app $dir
    if (Test-Path $src) {
        if (Test-Path $dst) { Remove-Item $dst -Recurse -Force }
        New-Item -ItemType Directory -Force -Path $dst | Out-Null
        Copy-Item (Join-Path $src "*") $dst -Recurse -Force
    }
}
# tools: merge repo tools, but never delete the bundled Python runtime / injector payload
$toolsSrc = Join-Path $root "tools"
$toolsDst = Join-Path $app "tools"
New-Item -ItemType Directory -Force -Path $toolsDst | Out-Null
foreach ($child in (Get-ChildItem $toolsSrc -Directory)) {
    if ($child.Name -in @('python', 'inject')) { continue }
    $dst = Join-Path $toolsDst $child.Name
    if (Test-Path $dst) { Remove-Item $dst -Recurse -Force }
    Copy-Item $child.FullName $dst -Recurse -Force
}
$pyExe = Join-Path $toolsDst 'python\python.exe'
$injectExe = Join-Path $toolsDst 'inject\injector.exe'
Write-Host "     tools/python: $(Test-Path $pyExe)  tools/inject: $(Test-Path $injectExe)"
$fontDir = Join-Path $app "assets\web\fonts"
New-Item -ItemType Directory -Force -Path $fontDir | Out-Null
$font = Join-Path $root "assets\fonts\youai-mushou-yuanti-M.ttf"
if (Test-Path $font) { Copy-Item $font $fontDir -Force }

Write-Host "[5/5] Done: $app\WarThunderDDL.exe" -ForegroundColor Green
