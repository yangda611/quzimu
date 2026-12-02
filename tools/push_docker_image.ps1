<#
.SYNOPSIS
    构建并推送 Quzimu All-in-One Docker 公开镜像，并生成新电脑极简部署包（约 5 KB）
.DESCRIPTION
    1. 校验本地 .runtime 中的纯净模型文件（PP-OCRv4 + MiniMax-Remover，不打包测试视频与缓存）。
    2. 使用 Docker BuildKit 分层构建 All-in-One 镜像（PyTorch CUDA 层 -> 模型层 -> 业务代码层），
       后续仅改代码重新推送时只上传几百 KB 增量层。
    3. 打上版本标签（如 v1.0.0）与 latest 标签并推送至公开镜像仓库（如阿里云 ACR / Docker Hub / GHCR）。
    4. 自动生成 dist/Quzimu-Docker-Deploy/ 与 dist/Quzimu-Docker-Deploy.zip（免 Git、免构建、免手动下模型），
       发给任意装好 NVIDIA 驱动与 Docker Desktop 的新电脑，双击「一键部署并启动.bat」即可上线。
.EXAMPLE
    .\tools\push_docker_image.ps1 -Image "registry.cn-hangzhou.aliyuncs.com/你的命名空间/quzimu"
.EXAMPLE
    .\tools\push_docker_image.ps1 -Image "registry.cn-hangzhou.aliyuncs.com/你的命名空间/quzimu" -SkipPush
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$Image,
    [string]$Tag = "",
    [string]$BaseImage = "",
    [int]$Port = 8765,
    [string]$AdminPassword = "",
    [string]$GitHubProxy = "",
    [string]$DeployOutDir = "",
    [switch]$Slim,
    [switch]$SkipBuild,
    [switch]$SkipPush,
    [switch]$NoZip
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $DeployOutDir) { $DeployOutDir = Join-Path $repoRoot "dist\Quzimu-Docker-Deploy" }
$DeployOutDir = [System.IO.Path]::GetFullPath($DeployOutDir)

function Run-Cmd([string]$program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $program $($arguments -join ' ')" }
}

function Read-AppVersion([string]$root) {
    $initPath = Join-Path $root "quzimu\__init__.py"
    if (Test-Path -LiteralPath $initPath) {
        $text = Get-Content -LiteralPath $initPath -Raw -Encoding UTF8
        if ($text -match '__version__\s*=\s*["'']([^"'']+)["'']') {
            return $Matches[1]
        }
    }
    return "1.0.0"
}

function Split-ImageRef([string]$rawImage) {
    $trimmed = $rawImage.Trim().TrimEnd('/')
    $lastSlash = $trimmed.LastIndexOf('/')
    $lastColon = $trimmed.LastIndexOf(':')
    if ($lastColon -gt $lastSlash) {
        return @{
            Repo = $trimmed.Substring(0, $lastColon)
            Tag  = $trimmed.Substring($lastColon + 1)
        }
    }
    return @{
        Repo = $trimmed
        Tag  = ""
    }
}

$parsed = Split-ImageRef $Image
$imageRepo = $parsed.Repo
$appVersion = Read-AppVersion $repoRoot
$versionTag = if ($Tag) { $Tag } elseif ($parsed.Tag) { $parsed.Tag } else { "v$appVersion" }
$latestRef = "${imageRepo}:latest"
$versionRef = "${imageRepo}:${versionTag}"
$buildTarget = if ($Slim) { "slim" } else { "allinone" }

Write-Host "============================================================" -ForegroundColor Green
Write-Host "  Quzimu Docker 镜像构建与仓库发布" -ForegroundColor Green
Write-Host "  构建目标:   $buildTarget" -ForegroundColor White
Write-Host "  版本标签:   $versionRef" -ForegroundColor Cyan
Write-Host "  最新标签:   $latestRef" -ForegroundColor Cyan
Write-Host "  部署包输出: $DeployOutDir" -ForegroundColor White
Write-Host "============================================================" -ForegroundColor Green

# 1. Verify Docker daemon & required model files
Write-Host "[1/4] 检查 Docker 状态与纯净模型文件 ..." -ForegroundColor Yellow
& docker info *> $null
if ($LASTEXITCODE -ne 0) { throw "未检测到运行中的 Docker，请先启动 Docker Desktop。" }

if (-not $Slim -and -not $SkipBuild) {
    $requiredFiles = @(
        @{ Rel = ".runtime\ocr\ch_PP-OCRv4_det_server.onnx"; Sha256 = "cfa39a3f298f6d3fc71789834d15da36d11a6c59b489fc16ea4733728012f786" },
        @{ Rel = ".runtime\ocr\ch_PP-OCRv4_det_mobile.onnx"; Sha256 = "d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9" },
        @{ Rel = ".runtime\minimax-remover\transformer_minimax_remover.py"; Sha256 = "" },
        @{ Rel = ".runtime\minimax-remover\scheduler\scheduler_config.json"; Sha256 = "" },
        @{ Rel = ".runtime\minimax-remover\vae\config.json"; Sha256 = "" },
        @{ Rel = ".runtime\minimax-remover\vae\diffusion_pytorch_model.safetensors"; Sha256 = "" },
        @{ Rel = ".runtime\minimax-remover\transformer\config.json"; Sha256 = "" },
        @{ Rel = ".runtime\minimax-remover\transformer\diffusion_pytorch_model.safetensors"; Sha256 = "" }
    )
    foreach ($item in $requiredFiles) {
        $full = Join-Path $repoRoot $item.Rel
        if (-not (Test-Path -LiteralPath $full)) {
            throw "缺少 All-in-One 必需模型文件: $($item.Rel)。请先补齐模型，或加 -Slim 仅构建不含模型的基础镜像。"
        }
        if ($item.Sha256) {
            $hash = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($hash -ne $item.Sha256) {
                throw "模型 SHA-256 校验失败: $($item.Rel)（期望 $($item.Sha256)，实际 $hash）"
            }
        }
    }
    Write-Host "  -> 全部 8 个纯净模型文件校验通过（自动忽略测试视频与缓存）。" -ForegroundColor DarkGray
}

# 2. Build & tag image
if (-not $SkipBuild) {
    Write-Host "[2/4] 构建 Docker 镜像（target=$buildTarget）..." -ForegroundColor Yellow
    Set-Location -LiteralPath $repoRoot
    $env:DOCKER_BUILDKIT = "1"
    $buildArgs = @('build', '--target', $buildTarget, '-t', 'quzimu:cuda', '-t', $versionRef)
    if ($versionRef -ne $latestRef) {
        $buildArgs += @('-t', $latestRef)
    }
    if ($BaseImage) {
        $buildArgs += @('--build-arg', "BASE_IMAGE=$BaseImage")
    }
    $buildArgs += '.'
    Run-Cmd 'docker' $buildArgs
} else {
    Write-Host "[2/4] 跳过构建，直接给本地 quzimu:cuda 打标签 ..." -ForegroundColor Yellow
    $hasLocal = (& docker images -q "quzimu:cuda" 2>$null)
    if (-not $hasLocal) { throw "本地不存在 quzimu:cuda 镜像，请去掉 -SkipBuild 重新构建。" }
    Run-Cmd 'docker' @('tag', 'quzimu:cuda', $versionRef)
    if ($versionRef -ne $latestRef) {
        Run-Cmd 'docker' @('tag', 'quzimu:cuda', $latestRef)
    }
}

# 3. Push to Docker registry
if (-not $SkipPush) {
    Write-Host "[3/4] 推送镜像到仓库 ..." -ForegroundColor Yellow
    $registryHost = if ($imageRepo -match '^([^/]+\.[^/]+)/') { $Matches[1] } else { "docker.io" }
    try {
        Run-Cmd 'docker' @('push', $versionRef)
        if ($versionRef -ne $latestRef) {
            Run-Cmd 'docker' @('push', $latestRef)
        }
    } catch {
        Write-Host ""
        Write-Host "[提示] 推送失败，常见原因是尚未登录仓库。请先执行登录命令后再重试：" -ForegroundColor Red
        Write-Host "       docker login $registryHost" -ForegroundColor Yellow
        throw
    }
} else {
    Write-Host "[3/4] 已指定 -SkipPush，跳过推送仓库（可稍后手动执行 docker push $latestRef）。" -ForegroundColor DarkGray
}

# 4. Generate lightweight new-PC deploy kit (~5 KB, zero Git clone, zero docker build)
Write-Host "[4/4] 生成新电脑零代码极简部署包 ..." -ForegroundColor Yellow
if (Test-Path -LiteralPath $DeployOutDir) { Remove-Item -LiteralPath $DeployOutDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $DeployOutDir, (Join-Path $DeployOutDir "tools") | Out-Null

$composeContent = @"
services:
  quzimu:
    image: `${QUZIMU_IMAGE:-$latestRef}
    container_name: quzimu
    restart: unless-stopped
    shm_size: "2gb"
    ports:
      - "`${QUZIMU_PORT:-$Port}:8765"
    environment:
      QUZIMU_HOME: "/app"
      QUZIMU_IN_DOCKER: "1"
      QUZIMU_HOST: "0.0.0.0"
      QUZIMU_PORT: "8765"
      QUZIMU_DATA: "/app/data"
      QUZIMU_ADMIN_PASSWORD: "`${QUZIMU_ADMIN_PASSWORD:-}"
      QUZIMU_LAN_URLS: "`${QUZIMU_LAN_URLS:-}"
      QUZIMU_GITHUB_PROXY: "`${QUZIMU_GITHUB_PROXY:-}"
      QUZIMU_GITHUB_TOKEN: "`${QUZIMU_GITHUB_TOKEN:-}"
      QUZIMU_PYPI_INDEX: "`${QUZIMU_PYPI_INDEX:-https://pypi.tuna.tsinghua.edu.cn/simple}"
      QUZIMU_MINIMAX_STEPS: "`${QUZIMU_MINIMAX_STEPS:-6}"
      QUZIMU_REPAIR_WORKERS: "`${QUZIMU_REPAIR_WORKERS:-auto}"
      QUZIMU_PIPELINE_OVERLAP: "`${QUZIMU_PIPELINE_OVERLAP:-1}"
      QUZIMU_DEDUP_WORKERS: "`${QUZIMU_DEDUP_WORKERS:-2}"
      PYTORCH_CUDA_ALLOC_CONF: "expandable_segments:True"
    volumes:
      - ./data:/app/data
      - ./app:/app/app
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
"@
[System.IO.File]::WriteAllText((Join-Path $DeployOutDir "docker-compose.yml"), $composeContent + "`r`n", [System.Text.UTF8Encoding]::new($false))

$envExample = @"
# Quzimu 新电脑 Docker 部署配置（首次运行「一键部署并启动.bat」会自动生成 .env）
QUZIMU_IMAGE=$latestRef
QUZIMU_PORT=$Port
QUZIMU_ADMIN_PASSWORD=$AdminPassword
QUZIMU_LAN_URLS=
QUZIMU_GITHUB_PROXY=$GitHubProxy
QUZIMU_PYPI_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple
QUZIMU_MINIMAX_STEPS=6
QUZIMU_REPAIR_WORKERS=auto
QUZIMU_PIPELINE_OVERLAP=1
QUZIMU_DEDUP_WORKERS=2
"@
[System.IO.File]::WriteAllText((Join-Path $DeployOutDir ".env.example"), $envExample + "`r`n", [System.Text.UTF8Encoding]::new($false))

Copy-Item -LiteralPath (Join-Path $repoRoot "tools\deploy_docker.ps1") -Destination (Join-Path $DeployOutDir "tools\deploy_docker.ps1") -Force

$extraArgs = "-Image `"$latestRef`" -Port $Port"
if ($AdminPassword) { $extraArgs += " -AdminPassword `"$AdminPassword`"" }
if ($GitHubProxy) { $extraArgs += " -GitHubProxy `"$GitHubProxy`"" }

$startBat = @"
@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\deploy_docker.ps1" -DeployDir "%~dp0." -ConfigureFirewall $extraArgs
pause
"@
[System.IO.File]::WriteAllText((Join-Path $DeployOutDir "一键部署并启动.bat"), $startBat, [System.Text.UTF8Encoding]::new($false))

$updateImgBat = @"
@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\deploy_docker.ps1" -DeployDir "%~dp0." -Pull $extraArgs
pause
"@
[System.IO.File]::WriteAllText((Join-Path $DeployOutDir "拉取最新镜像并重启.bat"), $updateImgBat, [System.Text.UTF8Encoding]::new($false))

$logsBat = @"
@echo off
chcp 65001 >nul
cd /d "%~dp0"
docker compose logs -f quzimu
pause
"@
[System.IO.File]::WriteAllText((Join-Path $DeployOutDir "查看运行日志.bat"), $logsBat, [System.Text.UTF8Encoding]::new($false))

$stopBat = @"
@echo off
chcp 65001 >nul
cd /d "%~dp0"
docker compose down
echo [OK] Quzimu Docker 服务已停止。
pause
"@
[System.IO.File]::WriteAllText((Join-Path $DeployOutDir "停止服务.bat"), $stopBat, [System.Text.UTF8Encoding]::new($false))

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
[System.IO.File]::WriteAllText((Join-Path $DeployOutDir "放行局域网防火墙.bat"), $fwBat, [System.Text.UTF8Encoding]::new($false))

$readmeTxt = @"
Quzimu 新电脑零代码 Docker 部署说明
====================================

当前公开镜像: $latestRef
镜像内置: Python 3.12 + PyTorch CUDA 12.6 + cuDNN 9 + FFmpeg + PP-OCRv4 + MiniMax-Remover 模型

【前置条件（新电脑仅需装这两样，无需 Git / Python / CUDA Toolkit）】
1. 安装新版 NVIDIA 显卡驱动（终端输入 nvidia-smi 可看到显卡即可）
2. 安装并启动 Docker Desktop（开启 WSL2 后端）

【Windows 新电脑一键上线】
1. 解压本文件夹到任意非中文路径（如 D:\Quzimu）
2. 双击「一键部署并启动.bat」（首次自动从仓库拉取镜像，无需手动下载模型）
3. 如需局域网其他电脑访问，右键以管理员身份运行一次「放行局域网防火墙.bat」

【Linux GPU 服务器一键上线】
  docker compose pull && docker compose up -d

【后续升级】
- 日常业务代码升级：直接在网页「团队队列监控 -> 一键更新并重启」秒级热更新（< 1 MB）
- 底座镜像大版本升级：双击「拉取最新镜像并重启.bat」（仅下载增量层）
"@
[System.IO.File]::WriteAllText((Join-Path $DeployOutDir "部署说明.txt"), $readmeTxt + "`r`n", [System.Text.UTF8Encoding]::new($false))

$zipPath = "$DeployOutDir.zip"
if (-not $NoZip) {
    if (Test-Path -LiteralPath $zipPath) { Remove-Item -LiteralPath $zipPath -Force }
    Compress-Archive -Path (Join-Path $DeployOutDir "*") -DestinationPath $zipPath -Force
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host "  完成！" -ForegroundColor Green
Write-Host "  公开镜像地址: $latestRef" -ForegroundColor Cyan
Write-Host "  新机部署目录: $DeployOutDir" -ForegroundColor White
if (-not $NoZip) {
    $zipKB = [math]::Round((Get-Item -LiteralPath $zipPath).Length / 1KB, 1)
    Write-Host "  新机部署压缩包: $zipPath ($zipKB KB)" -ForegroundColor Yellow
    Write-Host "  -> 直接把这个几 KB 的 zip 发给新电脑，解压后双击「一键部署并启动.bat」即可！" -ForegroundColor White
}
Write-Host "============================================================" -ForegroundColor Green
