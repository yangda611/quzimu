<#
.SYNOPSIS
    从开发机一键导出「Windows Docker 离线部署包」
.DESCRIPTION
    构建 quzimu:cuda 镜像并导出为 quzimu-cuda-image.tar，连同 docker-compose.yml、
    纯净模型文件（PP-OCRv4 + MiniMax-Remover）与一键导入启动脚本打包到 dist/Quzimu-Docker-Bundle/。
    拷贝到公司已装 Docker Desktop 的 Windows GPU 电脑后，双击「一键导入并启动Docker.bat」即可上线，
    且后续升级只需在网页内一键热更新 200 KB 代码包。
#>
param(
    [string]$OutDir = "",
    [int]$Port = 8765,
    [string]$AdminPassword = "",
    [string]$GitHubProxy = "",
    [switch]$SkipBuild,
    [switch]$SkipModels,
    [switch]$IncludeFallback
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $OutDir) { $OutDir = Join-Path $repoRoot "dist\Quzimu-Docker-Bundle" }
$OutDir = [System.IO.Path]::GetFullPath($OutDir)

function Run-Cmd([string]$program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $program $($arguments -join ' ')" }
}

Write-Host "============================================================" -ForegroundColor Green
Write-Host "  导出 Quzimu Docker 离线部署包" -ForegroundColor Green
Write-Host "  输出目录: $OutDir" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green

& docker info *> $null
if ($LASTEXITCODE -ne 0) { throw "未检测到运行中的 Docker，请先启动 Docker Desktop。" }

# 1. Build image unless -SkipBuild
$hasImage = (& docker images -q "quzimu:cuda" 2>$null)
if (-not $SkipBuild -or -not $hasImage) {
    Write-Host "[1/4] 构建 Docker 镜像 quzimu:cuda ..." -ForegroundColor Yellow
    Set-Location -LiteralPath $repoRoot
    Run-Cmd 'docker' @('compose', 'build')
} else {
    Write-Host "[1/4] 复用本地已有镜像 quzimu:cuda ..." -ForegroundColor DarkGray
}

# 2. Export image tar
Write-Host "[2/4] 导出离线镜像 quzimu-cuda-image.tar ..." -ForegroundColor Yellow
if (Test-Path -LiteralPath $OutDir) { Remove-Item -LiteralPath $OutDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $OutDir, (Join-Path $OutDir "tools"), (Join-Path $OutDir "data"), (Join-Path $OutDir "app"), (Join-Path $OutDir ".runtime") | Out-Null
Run-Cmd 'docker' @('save', '-o', (Join-Path $OutDir "quzimu-cuda-image.tar"), 'quzimu:cuda')

Copy-Item -LiteralPath (Join-Path $repoRoot "docker-compose.yml") -Destination (Join-Path $OutDir "docker-compose.yml") -Force
Copy-Item -LiteralPath (Join-Path $repoRoot ".env.docker.example") -Destination (Join-Path $OutDir ".env.docker.example") -Force
Copy-Item -LiteralPath (Join-Path $repoRoot "tools\deploy_docker.ps1") -Destination (Join-Path $OutDir "tools\deploy_docker.ps1") -Force
Copy-Item -LiteralPath (Join-Path $repoRoot "README.md") -Destination (Join-Path $OutDir "README.md") -Force

# 3. Copy ONLY clean required models
if (-not $SkipModels) {
    Write-Host "[3/4] 拷贝纯净模型文件（PP-OCRv4 + MiniMax-Remover）..." -ForegroundColor Yellow
    $srcRuntime = Join-Path $repoRoot ".runtime"
    $dstRuntime = Join-Path $OutDir ".runtime"
    foreach ($sub in @("ocr", "lama", "propainter", "minimax-remover")) {
        New-Item -ItemType Directory -Force -Path (Join-Path $dstRuntime $sub) | Out-Null
    }
    foreach ($f in @("ch_PP-OCRv4_det_server.onnx", "ch_PP-OCRv4_det_mobile.onnx")) {
        $p = Join-Path "$srcRuntime\ocr" $f
        if (Test-Path -LiteralPath $p) { Copy-Item -LiteralPath $p -Destination (Join-Path "$dstRuntime\ocr" $f) -Force }
    }
    $mmFiles = @(
        "transformer_minimax_remover.py",
        "scheduler\scheduler_config.json",
        "transformer\config.json",
        "transformer\diffusion_pytorch_model.safetensors",
        "vae\config.json",
        "vae\diffusion_pytorch_model.safetensors"
    )
    $hasMinimax = $true
    foreach ($rel in $mmFiles) {
        if (-not (Test-Path -LiteralPath (Join-Path "$srcRuntime\minimax-remover" $rel))) { $hasMinimax = $false; break }
    }
    if ($hasMinimax) {
        foreach ($rel in $mmFiles) {
            $dst = Join-Path "$dstRuntime\minimax-remover" $rel
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dst) | Out-Null
            Copy-Item -LiteralPath (Join-Path "$srcRuntime\minimax-remover" $rel) -Destination $dst -Force
        }
    }
    if ($IncludeFallback -or -not $hasMinimax) {
        if (Test-Path -LiteralPath "$srcRuntime\propainter") {
            $null = & robocopy "$srcRuntime\propainter" "$dstRuntime\propainter" /MIR /XD .git __pycache__ inputs results /NFL /NDL /NJH /NJS /NC /NS
            if ($LASTEXITCODE -ge 8) { throw "Robocopy propainter failed" }
        }
        if (Test-Path -LiteralPath "$srcRuntime\lama\big-lama.pt") {
            Copy-Item -LiteralPath "$srcRuntime\lama\big-lama.pt" -Destination "$dstRuntime\lama\big-lama.pt" -Force
        }
    }
} else {
    Write-Host "[3/4] 已指定 -SkipModels，跳过模型拷贝。" -ForegroundColor DarkGray
}

# 4. Generate double-click batch helpers
Write-Host "[4/4] 生成双击一键导入与运维脚本 ..." -ForegroundColor Yellow
$extraArgs = "-Port $Port"
if ($AdminPassword) { $extraArgs += " -AdminPassword `"$AdminPassword`"" }
if ($GitHubProxy) { $extraArgs += " -GitHubProxy `"$GitHubProxy`"" }

$startBat = @"
@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\deploy_docker.ps1" -DeployDir "%~dp0." -ConfigureFirewall $extraArgs
pause
"@
[System.IO.File]::WriteAllText((Join-Path $OutDir "一键导入并启动Docker.bat"), $startBat, [System.Text.UTF8Encoding]::new($false))

$logsBat = @"
@echo off
chcp 65001 >nul
cd /d "%~dp0"
docker compose logs -f quzimu
pause
"@
[System.IO.File]::WriteAllText((Join-Path $OutDir "查看运行日志.bat"), $logsBat, [System.Text.UTF8Encoding]::new($false))

$stopBat = @"
@echo off
chcp 65001 >nul
cd /d "%~dp0"
docker compose down
echo [OK] Quzimu Docker 服务已停止。
pause
"@
[System.IO.File]::WriteAllText((Join-Path $OutDir "停止Docker服务.bat"), $stopBat, [System.Text.UTF8Encoding]::new($false))

$fwBat = @"
@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
set "QUZIMU_PORT=$Port"
if exist "%~dp0.env" (
    for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%~dp0.env") do (
        if /i "%%~A"=="QUZIMU_PORT" if not "%%~B"=="" set "QUZIMU_PORT=%%~B"
    )
)
net session >nul 2>&1
if errorlevel 1 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b 0
)
netsh advfirewall firewall delete rule name="Quzimu LAN Server" >nul 2>&1
netsh advfirewall firewall add rule name="Quzimu LAN Server" dir=in action=allow protocol=TCP localport=%QUZIMU_PORT% profile=private,domain >nul
echo [OK] 已放行 Windows 防火墙入站端口 TCP %QUZIMU_PORT%。
pause
"@
[System.IO.File]::WriteAllText((Join-Path $OutDir "放行局域网防火墙.bat"), $fwBat, [System.Text.UTF8Encoding]::new($false))

Write-Host ""
Write-Host "Docker 离线部署包已导出至: $OutDir" -ForegroundColor Green
Write-Host "拷贝到公司装有 Docker Desktop 的 Windows GPU 电脑后，双击「一键导入并启动Docker.bat」即可完成部署！" -ForegroundColor White
