<#
.SYNOPSIS
    Quzimu Windows Docker 局域网一键部署脚本（支持网页一键热更新）
.DESCRIPTION
    自动检测 Docker Desktop、准备挂载目录（data / app / .runtime）、识别宿主机真实局域网 IP、
    生成 .env（含管理员口令与局域网地址）、导入离线镜像或构建镜像、启动容器并放行防火墙。
    启动后容器内由 launcher/supervisor.py 托管，后续代码升级可直接在网页点击「一键更新并重启」，
    无需重新 docker build 或拉取数 GB 镜像。
#>
param(
    [string]$DeployDir = "",
    [string]$Image = "",
    [int]$Port = 8765,
    [string]$AdminPassword = "",
    [string]$GitHubProxy = "",
    [string]$ImageTar = "",
    [bool]$UseChinaMirror = $true,
    [switch]$DownloadModels,
    [switch]$Pull,
    [switch]$Build,
    [switch]$ConfigureFirewall
)

$ErrorActionPreference = 'Stop'
$scriptRoot = Split-Path -Parent $PSScriptRoot
if (-not $DeployDir) {
    if (Test-Path -LiteralPath (Join-Path $PSScriptRoot "docker-compose.yml")) {
        $DeployDir = $PSScriptRoot
    } else {
        $DeployDir = $scriptRoot
    }
}
$DeployDir = [System.IO.Path]::GetFullPath($DeployDir)
Set-Location -LiteralPath $DeployDir

function Run-Cmd([string]$program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $program $($arguments -join ' ')" }
}

function Get-HostLanUrls([int]$listenPort) {
    $ips = @()
    try {
        $addrs = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
            Where-Object {
                $_.IPAddress -notlike '127.*' -and
                $_.IPAddress -notlike '169.254.*' -and
                $_.InterfaceAlias -notmatch 'vEthernet|WSL|Docker|Loopback'
            } | Select-Object -ExpandProperty IPAddress -Unique
        $ips += $addrs
    } catch {
        $ips += [System.Net.Dns]::GetHostAddresses([System.Net.Dns]::GetHostName()) |
            Where-Object { $_.AddressFamily -eq 'InterNetwork' -and $_.IPAddressToString -notlike '127.*' -and $_.IPAddressToString -notlike '169.254.*' } |
            ForEach-Object { $_.IPAddressToString }
    }
    $ranked = $ips | Sort-Object -Unique | Sort-Object {
        if ($_ -like '192.168.*') { 0 } elseif ($_ -like '10.*') { 1 } else { 2 }
    }
    return @($ranked | ForEach-Object { "http://${_}:${listenPort}" })
}

function Read-EnvMap([string]$path) {
    $map = [ordered]@{}
    if (-not (Test-Path -LiteralPath $path)) { return $map }
    foreach ($line in Get-Content -LiteralPath $path -Encoding UTF8) {
        $t = $line.Trim()
        if (-not $t -or $t.StartsWith('#')) { continue }
        $idx = $t.IndexOf('=')
        if ($idx -gt 0) {
            $k = $t.Substring(0, $idx).Trim()
            $v = $t.Substring($idx + 1).Trim()
            $map[$k] = $v
        }
    }
    return $map
}

function Download-Pinned([string]$url, [string]$dest, [string]$expectedSha256 = "") {
    if ((Test-Path -LiteralPath $dest)) {
        if (-not $expectedSha256 -or ((Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash -eq $expectedSha256)) { return }
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
    $actualUrl = $url
    if ($GitHubProxy -and ($url -like "https://github.com/*" -or $url -like "https://raw.githubusercontent.com/*")) {
        $actualUrl = "$($GitHubProxy.TrimEnd('/'))/$url"
    }
    $part = "$dest.part"
    Write-Host "  -> 下载: $actualUrl" -ForegroundColor Cyan
    Run-Cmd 'curl.exe' @('-fL', '--retry', '3', '-C', '-', '--output', $part, $actualUrl)
    if ($expectedSha256) {
        $hash = (Get-FileHash -LiteralPath $part -Algorithm SHA256).Hash
        if ($hash -ne $expectedSha256) {
            Remove-Item -LiteralPath $part -Force -ErrorAction SilentlyContinue
            throw "SHA-256 校验失败: $url"
        }
    }
    Move-Item -LiteralPath $part -Destination $dest -Force
}

Write-Host "============================================================" -ForegroundColor Green
Write-Host "  Quzimu Windows Docker 局域网服务端一键部署" -ForegroundColor Green
Write-Host "  部署目录: $DeployDir" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green

# 1. Verify Docker daemon
Write-Host "[1/5] 检查 Docker 运行状态 ..." -ForegroundColor Yellow
& docker info *> $null
if ($LASTEXITCODE -ne 0) {
    throw "未检测到运行中的 Docker。请先安装并启动 Docker Desktop（开启 WSL2 后端与 NVIDIA GPU 支持）。"
}

# 2. Ensure host directories exist before mount
Write-Host "[2/5] 准备宿主机持久化目录（data / app）..." -ForegroundColor Yellow
$dirsToCreate = @("data", "app")
if ($DownloadModels) {
    $dirsToCreate += @(".runtime\ocr", ".runtime\lama", ".runtime\propainter", ".runtime\minimax-remover")
}
foreach ($rel in $dirsToCreate) {
    New-Item -ItemType Directory -Force -Path (Join-Path $DeployDir $rel) | Out-Null
}

# 3. Prepare .env (Image + LAN URLs + Admin Password)
Write-Host "[3/5] 生成/更新 Docker .env 配置 ..." -ForegroundColor Yellow
$envPath = Join-Path $DeployDir ".env"
$envMap = Read-EnvMap $envPath
$lanUrls = Get-HostLanUrls $Port
if ($Image) { $envMap["QUZIMU_IMAGE"] = $Image }
if ($Port) { $envMap["QUZIMU_PORT"] = "$Port" }
if (-not $envMap["QUZIMU_LAN_URLS"] -and $lanUrls.Count -gt 0) {
    $envMap["QUZIMU_LAN_URLS"] = ($lanUrls -join ",")
}
if ($AdminPassword) {
    $envMap["QUZIMU_ADMIN_PASSWORD"] = $AdminPassword
} elseif (-not $envMap["QUZIMU_ADMIN_PASSWORD"]) {
    $rand = -join ((48..57 + 97..122) | Get-Random -Count 6 | ForEach-Object { [char]$_ })
    $envMap["QUZIMU_ADMIN_PASSWORD"] = "quzimu-$rand"
}
if ($GitHubProxy) { $envMap["QUZIMU_GITHUB_PROXY"] = $GitHubProxy }
if (-not $envMap["QUZIMU_PYPI_INDEX"]) {
    $envMap["QUZIMU_PYPI_INDEX"] = if ($UseChinaMirror) { "https://pypi.tuna.tsinghua.edu.cn/simple" } else { "" }
}
if (-not $envMap["QUZIMU_MINIMAX_STEPS"]) { $envMap["QUZIMU_MINIMAX_STEPS"] = "6" }
if (-not $envMap["QUZIMU_REPAIR_WORKERS"]) { $envMap["QUZIMU_REPAIR_WORKERS"] = "auto" }
if (-not $envMap["QUZIMU_PIPELINE_OVERLAP"]) { $envMap["QUZIMU_PIPELINE_OVERLAP"] = "1" }
if (-not $envMap["QUZIMU_DEDUP_WORKERS"]) { $envMap["QUZIMU_DEDUP_WORKERS"] = "2" }

$envLines = @("# Auto-managed by deploy_docker.ps1")
foreach ($key in $envMap.Keys) { $envLines += "$key=$($envMap[$key])" }
[System.IO.File]::WriteAllText($envPath, ($envLines -join "`r`n") + "`r`n", [System.Text.UTF8Encoding]::new($false))

# Optional: download OCR + MiniMax-Remover models if requested
if ($DownloadModels) {
    Write-Host "  -> 检查并下载 PP-OCRv4 与 MiniMax-Remover 模型 ..." -ForegroundColor Cyan
    $rt = Join-Path $DeployDir ".runtime"
    Download-Pinned 'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv4/det/ch_PP-OCRv4_det_server.onnx' `
        "$rt\ocr\ch_PP-OCRv4_det_server.onnx" 'cfa39a3f298f6d3fc71789834d15da36d11a6c59b489fc16ea4733728012f786'
    Download-Pinned 'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv4/det/ch_PP-OCRv4_det_mobile.onnx' `
        "$rt\ocr\ch_PP-OCRv4_det_mobile.onnx" 'd2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9'
    Download-Pinned 'https://raw.githubusercontent.com/zibojia/MiniMax-Remover/main/transformer_minimax_remover.py' `
        "$rt\minimax-remover\transformer_minimax_remover.py"
    $hfBase = if ($UseChinaMirror) { "https://hf-mirror.com/zibojia/minimax-remover/resolve/main" } else { "https://huggingface.co/zibojia/minimax-remover/resolve/main" }
    foreach ($rel in @(
        "scheduler/scheduler_config.json",
        "transformer/config.json",
        "transformer/diffusion_pytorch_model.safetensors",
        "vae/config.json",
        "vae/diffusion_pytorch_model.safetensors"
    )) {
        Download-Pinned "$hfBase/$rel" (Join-Path "$rt\minimax-remover" ($rel -replace '/', '\'))
    }
}

# 4. Load offline image tar OR pull registry image OR build/start via docker compose
Write-Host "[4/5] 准备 Docker 镜像并启动容器 ..." -ForegroundColor Yellow
if (-not $ImageTar) {
    foreach ($cand in @("quzimu-cuda-image.tar", "quzimu-cuda-image.tar.gz")) {
        $p = Join-Path $DeployDir $cand
        if (Test-Path -LiteralPath $p) { $ImageTar = $p; break }
    }
}

$targetImage = if ($envMap["QUZIMU_IMAGE"]) { $envMap["QUZIMU_IMAGE"] } else { "quzimu:cuda" }
$hasDockerfile = Test-Path -LiteralPath (Join-Path $DeployDir "Dockerfile")
$isRemoteImage = ($targetImage -like "*/*")

if ($ImageTar -and (Test-Path -LiteralPath $ImageTar)) {
    Write-Host "  -> 检测到离线镜像包，正在导入: $ImageTar" -ForegroundColor Cyan
    Run-Cmd 'docker' @('load', '-i', $ImageTar)
    Run-Cmd 'docker' @('compose', 'up', '-d', '--no-build')
} elseif ($isRemoteImage -or (-not $hasDockerfile)) {
    $hasLocal = (& docker images -q $targetImage 2>$null)
    if ($Pull -or -not $hasLocal) {
        Write-Host "  -> 正在从镜像仓库拉取: $targetImage" -ForegroundColor Cyan
        Run-Cmd 'docker' @('compose', 'pull')
    } else {
        Write-Host "  -> 复用本地已拉取镜像: $targetImage（如需强制更新请传 -Pull）" -ForegroundColor DarkGray
    }
    Run-Cmd 'docker' @('compose', 'up', '-d', '--no-build')
} else {
    $hasImage = (& docker images -q $targetImage 2>$null)
    if ($Build -or -not $hasImage) {
        Run-Cmd 'docker' @('compose', 'up', '-d', '--build')
    } else {
        Run-Cmd 'docker' @('compose', 'up', '-d')
    }
}

# 5. Optional Windows Firewall configuration + health wait
if ($ConfigureFirewall) {
    Write-Host "[5/5] 配置 Windows 防火墙放行 TCP $Port ..." -ForegroundColor Yellow
    $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if ($isAdmin) {
        netsh advfirewall firewall delete rule name="Quzimu LAN Server" 2>$null | Out-Null
        netsh advfirewall firewall add rule name="Quzimu LAN Server" dir=in action=allow protocol=TCP localport=$Port profile=private,domain | Out-Null
    } else {
        Write-Host "  [提示] 当前非管理员终端，请右键以管理员身份运行「放行局域网防火墙.bat」以开放端口 $Port。" -ForegroundColor Yellow
    }
} else {
    Write-Host "[5/5] 等待服务健康检查通过 ..." -ForegroundColor Yellow
}

$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 2
        if ($resp.ok) { $ready = $true; break }
    } catch {}
    Start-Sleep -Seconds 1
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
if ($ready) {
    Write-Host "  Quzimu Docker 局域网服务端已启动就绪！" -ForegroundColor Green
} else {
    Write-Host "  容器已启动（仍在初始化中，可用 docker compose logs -f quzimu 查看日志）" -ForegroundColor Yellow
}
Write-Host "  本机访问地址:     http://127.0.0.1:$Port" -ForegroundColor White
if ($envMap["QUZIMU_LAN_URLS"]) {
    Write-Host "  局域网访问地址:   $($envMap['QUZIMU_LAN_URLS'])" -ForegroundColor Cyan
}
Write-Host "  网页管理员口令:   $($envMap['QUZIMU_ADMIN_PASSWORD'])" -ForegroundColor Yellow
Write-Host "  以后升级代码:     在网页「团队队列监控 -> 局域网服务端与一键更新」点一键更新或上传 zip，无需重编 Docker 镜像！" -ForegroundColor White
Write-Host "============================================================" -ForegroundColor Green
