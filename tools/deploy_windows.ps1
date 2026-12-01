<#
.SYNOPSIS
    Quzimu Windows 局域网服务端在线一键部署脚本（免预先安装 Python 3.12 与 Git）
.DESCRIPTION
    自动下载独立便携版 Python 3.12（python-build-standalone）、PyTorch CUDA 12.6、FFmpeg、
    PP-OCRv4 与 MiniMax-Remover（默认使用国内镜像），生成 app/current 与守护启动脚本，
    支持网页一键热更新、防火墙放行与开机自启。
#>
param(
    [string]$InstallDir = "",
    [int]$Port = 8765,
    [string]$AdminPassword = "",
    [string]$GitHubProxy = "",
    [bool]$UseChinaMirror = $true,
    [switch]$SkipCuda,
    [switch]$SkipMinimax,
    [switch]$IncludeFallback,
    [switch]$ConfigureFirewall,
    [switch]$InstallAutoStart
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $InstallDir) { $InstallDir = $repoRoot }
$InstallDir = [System.IO.Path]::GetFullPath($InstallDir)
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null

$PythonArchiveUrl = "https://github.com/astral-sh/python-build-standalone/releases/download/20250317/cpython-3.12.9+20250317-x86_64-pc-windows-msvc-install_only.tar.gz"
$PypiIndex = if ($UseChinaMirror) { "https://pypi.tuna.tsinghua.edu.cn/simple" } else { "" }

function Resolve-DownloadUrl([string]$url) {
    if ($GitHubProxy -and ($url -like "https://github.com/*" -or $url -like "https://raw.githubusercontent.com/*")) {
        $prefix = $GitHubProxy.TrimEnd('/') + '/'
        return "$prefix$url"
    }
    return $url
}

function Run-Cmd([string]$program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $program $($arguments -join ' ')" }
}

function Download-File([string]$url, [string]$dest, [string]$expectedSha256 = "") {
    if ((Test-Path -LiteralPath $dest)) {
        if (-not $expectedSha256 -or ((Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash -eq $expectedSha256)) {
            return
        }
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
    $part = "$dest.part"
    $actualUrl = Resolve-DownloadUrl $url
    Write-Host "  -> 下载: $actualUrl" -ForegroundColor Cyan
    Run-Cmd 'curl.exe' @('-fL', '--retry', '3', '--retry-delay', '2', '-C', '-', '--output', $part, $actualUrl)
    if ($expectedSha256) {
        $actualHash = (Get-FileHash -LiteralPath $part -Algorithm SHA256).Hash
        if ($actualHash -ne $expectedSha256) {
            Remove-Item -LiteralPath $part -Force -ErrorAction SilentlyContinue
            throw "SHA-256 校验失败: $url (expected $expectedSha256, got $actualHash)"
        }
    }
    Move-Item -LiteralPath $part -Destination $dest -Force
}

Write-Host "============================================================" -ForegroundColor Green
Write-Host "  Quzimu Windows 局域网服务端一键部署" -ForegroundColor Green
Write-Host "  目标目录: $InstallDir" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green

$runtimeDir = Join-Path $InstallDir ".runtime"
$cacheDir = Join-Path $runtimeDir "build-cache"
$pythonDir = Join-Path $InstallDir "python"
$pythonExe = Join-Path $pythonDir "python.exe"
New-Item -ItemType Directory -Force -Path $runtimeDir, $cacheDir | Out-Null

# 1. Install relocatable standalone Python 3.12 (no system Python required)
if (-not (Test-Path -LiteralPath $pythonExe)) {
    Write-Host "[1/6] 安装独立便携版 Python 3.12 ..." -ForegroundColor Yellow
    $pyArchive = Join-Path $cacheDir "cpython-3.12.9-win64.tar.gz"
    Download-File $PythonArchiveUrl $pyArchive
    $extractTmp = Join-Path $cacheDir "py-extract"
    if (Test-Path -LiteralPath $extractTmp) { Remove-Item -LiteralPath $extractTmp -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $extractTmp | Out-Null
    Run-Cmd 'tar.exe' @('-xzf', $pyArchive, '-C', $extractTmp)
    Move-Item -LiteralPath (Join-Path $extractTmp "python") -Destination $pythonDir -Force
    Remove-Item -LiteralPath $extractTmp -Recurse -Force
} else {
    Write-Host "[1/6] 便携版 Python 3.12 已就绪，跳过下载。" -ForegroundColor DarkGray
}

# 2. Populate managed app/current & launcher/
Write-Host "[2/6] 同步业务代码至 app\current 与 launcher ..." -ForegroundColor Yellow
$appCurrent = Join-Path $InstallDir "app\current"
$launcherDir = Join-Path $InstallDir "launcher"
New-Item -ItemType Directory -Force -Path $appCurrent, $launcherDir | Out-Null

if (Test-Path -LiteralPath (Join-Path $repoRoot "quzimu\__init__.py")) {
    $dstPkg = Join-Path $appCurrent "quzimu"
    if (Test-Path -LiteralPath $dstPkg) { Remove-Item -LiteralPath $dstPkg -Recurse -Force }
    Copy-Item -LiteralPath (Join-Path $repoRoot "quzimu") -Destination $dstPkg -Recurse -Force
    Get-ChildItem -Path $dstPkg -Directory -Recurse -Filter "__pycache__" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
    Copy-Item -LiteralPath (Join-Path $repoRoot "requirements.txt") -Destination (Join-Path $appCurrent "requirements.txt") -Force
}
if (Test-Path -LiteralPath (Join-Path $repoRoot "launcher\supervisor.py")) {
    Copy-Item -LiteralPath (Join-Path $repoRoot "launcher\supervisor.py") -Destination (Join-Path $launcherDir "supervisor.py") -Force
    Copy-Item -LiteralPath (Join-Path $repoRoot "launcher\write_windows_scripts.py") -Destination (Join-Path $launcherDir "write_windows_scripts.py") -Force
}

# 3. Install Python dependencies + PyTorch CUDA 12.6
Write-Host "[3/6] 安装 Python 依赖与 PyTorch CUDA 12.6 ..." -ForegroundColor Yellow
$reqPath = Join-Path $appCurrent "requirements.txt"
$pipBase = @('-m', 'pip', 'install', '--disable-pip-version-check')
if (-not $SkipCuda) {
    $localTorch = Get-ChildItem -Path (Join-Path $repoRoot ".runtime\wheels\torch-2.7.1*cu126*cp312*.whl") -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($localTorch) {
        Write-Host "  -> 复用本地缓存 wheel: $($localTorch.Name)" -ForegroundColor Cyan
        Run-Cmd $pythonExe ($pipBase + @($localTorch.FullName, 'torchvision==0.22.1', '--index-url', 'https://download.pytorch.org/whl/cu126'))
    } else {
        Run-Cmd $pythonExe ($pipBase + @('torch==2.7.1', 'torchvision==0.22.1', '--index-url', 'https://download.pytorch.org/whl/cu126'))
    }
}
$reqArgs = $pipBase + @('-r', $reqPath, 'huggingface_hub')
if ($PypiIndex) { $reqArgs += @('-i', $PypiIndex) }
Run-Cmd $pythonExe $reqArgs

# 4. FFmpeg
Write-Host "[4/6] 检查 FFmpeg / FFprobe ..." -ForegroundColor Yellow
$ffmpegDir = Join-Path $runtimeDir "ffmpeg"
$hasFfmpeg = (Test-Path -LiteralPath (Join-Path $ffmpegDir "bin\ffprobe.exe")) -or
             (Get-ChildItem -Path "$ffmpegDir\*\bin\ffprobe.exe" -ErrorAction SilentlyContinue)
if (-not $hasFfmpeg) {
    $ffZip = Join-Path $cacheDir "ffmpeg-essentials.zip"
    Download-File "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" $ffZip
    Expand-Archive -LiteralPath $ffZip -DestinationPath $ffmpegDir -Force
}

# 5. AI Models (PP-OCRv4 + MiniMax-Remover + optional fallback)
if (-not $SkipCuda) {
    Write-Host "[5/6] 下载并校验 AI 模型（PP-OCRv4 & MiniMax-Remover）..." -ForegroundColor Yellow
    Download-File 'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv4/det/ch_PP-OCRv4_det_server.onnx' `
        "$runtimeDir\ocr\ch_PP-OCRv4_det_server.onnx" 'cfa39a3f298f6d3fc71789834d15da36d11a6c59b489fc16ea4733728012f786'
    Download-File 'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv4/det/ch_PP-OCRv4_det_mobile.onnx' `
        "$runtimeDir\ocr\ch_PP-OCRv4_det_mobile.onnx" 'd2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9'

    if (-not $SkipMinimax) {
        $minimaxDir = Join-Path $runtimeDir "minimax-remover"
        New-Item -ItemType Directory -Force -Path $minimaxDir | Out-Null
        Download-File 'https://raw.githubusercontent.com/zibojia/MiniMax-Remover/main/transformer_minimax_remover.py' `
            (Join-Path $minimaxDir "transformer_minimax_remover.py")
        if ($UseChinaMirror -and -not $env:HF_ENDPOINT) {
            $env:HF_ENDPOINT = "https://hf-mirror.com"
            Write-Host "  -> 已启用 HuggingFace 国内镜像: $($env:HF_ENDPOINT)" -ForegroundColor Cyan
        }
        $hfScript = "from huggingface_hub import snapshot_download; snapshot_download('zibojia/minimax-remover', allow_patterns=['vae/*','transformer/*','scheduler/*'], local_dir=r'$minimaxDir')"
        Run-Cmd $pythonExe @('-c', $hfScript)
    }

    if ($IncludeFallback) {
        $ppDir = Join-Path $runtimeDir "propainter"
        if (-not (Test-Path -LiteralPath "$ppDir\model\propainter.py")) {
            $ppZip = Join-Path $cacheDir "propainter-master.zip"
            Download-File 'https://github.com/sczhou/ProPainter/archive/refs/heads/master.zip' $ppZip
            $ppTmp = Join-Path $cacheDir "pp-extract"
            if (Test-Path -LiteralPath $ppTmp) { Remove-Item -LiteralPath $ppTmp -Recurse -Force }
            Expand-Archive -LiteralPath $ppZip -DestinationPath $ppTmp -Force
            $inner = Get-ChildItem -Path $ppTmp -Directory | Select-Object -First 1
            Move-Item -LiteralPath $inner.FullName -Destination $ppDir -Force
            Remove-Item -LiteralPath $ppTmp -Recurse -Force
        }
        $ppWeights = 'https://github.com/sczhou/ProPainter/releases/download/v0.1.0'
        Download-File "$ppWeights/ProPainter.pth" "$ppDir\weights\ProPainter.pth" '12c070c4b48f374c91d8a2a17851140b85c159621080989f9e191bbc18bd6591'
        Download-File "$ppWeights/raft-things.pth" "$ppDir\weights\raft-things.pth" 'fcfa4125d6418f4de95d84aec20a3c5f4e205101715a79f193243c186ac9a7e1'
        Download-File "$ppWeights/recurrent_flow_completion.pth" "$ppDir\weights\recurrent_flow_completion.pth" '22939a1a7900da878dbe1ccd011d646b1bfb30b8290039d8ff0e0c2fefbfd283'
        Download-File 'https://github.com/enesmsahin/simple-lama-inpainting/releases/download/v0.1.0/big-lama.pt' `
            "$runtimeDir\lama\big-lama.pt" '7ba7aa7ac37a4d41fdbbeba3a2af7ead18058552997e3a3cd1a3b2210c9e6b4c'
    }
} else {
    Write-Host "[5/6] 已指定 -SkipCuda，跳过 AI 模型下载。" -ForegroundColor DarkGray
}

# 6. Generate Windows helper scripts & self-check
Write-Host "[6/6] 生成一键启动、防火墙与开机自启脚本 ..." -ForegroundColor Yellow
Run-Cmd $pythonExe @(
    (Join-Path $launcherDir "write_windows_scripts.py"),
    '--target', $InstallDir,
    '--port', "$Port",
    '--host', '0.0.0.0',
    '--admin-password', $AdminPassword,
    '--github-proxy', $GitHubProxy
)

if ($ConfigureFirewall) {
    netsh advfirewall firewall delete rule name="Quzimu LAN Server" 2>$null | Out-Null
    netsh advfirewall firewall add rule name="Quzimu LAN Server" dir=in action=allow protocol=TCP localport=$Port profile=private,domain | Out-Null
}
if ($InstallAutoStart) {
    $vbsPath = Join-Path $InstallDir "后台静默启动.vbs"
    schtasks /Create /TN "QuzimuLANServer" /TR "wscript.exe `"$vbsPath`"" /SC ONLOGON /RL LIMITED /F | Out-Null
}

$env:QUZIMU_HOME = $InstallDir
$env:PYTHONPATH = $appCurrent
Run-Cmd $pythonExe @('-c', 'from quzimu import __version__; from quzimu.repair import cuda_status, subtitle_detector_installed; print("Quzimu v" + __version__, "CUDA:", cuda_status(), "OCR:", subtitle_detector_installed())')

Write-Host ""
Write-Host "部署完成！请双击以下文件启动局域网服务：" -ForegroundColor Green
Write-Host "  1. 首次运行先双击: $(Join-Path $InstallDir '放行局域网防火墙.bat')" -ForegroundColor White
Write-Host "  2. 启动服务端:     $(Join-Path $InstallDir '启动去字幕服务端.bat')" -ForegroundColor White
Write-Host "  3. 可选开机自启:   $(Join-Path $InstallDir '安装开机自启.bat')" -ForegroundColor White
