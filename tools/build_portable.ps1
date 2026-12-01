<#
.SYNOPSIS
    从开发机一键导出「Windows 离线便携服务端整合包」
.DESCRIPTION
    导出干净、可跨机拷贝的便携目录（内置独立 Python 3.12 + PyTorch CUDA + FFmpeg + 必需模型 + 守护启动器），
    自动剔除测试视频、日志、.venv 与本地 data/。拷贝到公司新 Windows GPU 电脑后直接双击即可提供局域网服务。
#>
param(
    [string]$OutDir = "",
    [int]$Port = 8765,
    [string]$AdminPassword = "",
    [string]$GitHubProxy = "",
    [bool]$UseChinaMirror = $true,
    [switch]$IncludeFallback,
    [switch]$SkipModels,
    [switch]$CreateZip
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $OutDir) { $OutDir = Join-Path $repoRoot "dist\Quzimu-Windows-Portable" }
$OutDir = [System.IO.Path]::GetFullPath($OutDir)

$PythonArchiveUrl = "https://github.com/astral-sh/python-build-standalone/releases/download/20250317/cpython-3.12.9+20250317-x86_64-pc-windows-msvc-install_only.tar.gz"
$PypiIndex = if ($UseChinaMirror) { "https://pypi.tuna.tsinghua.edu.cn/simple" } else { "" }
$cacheDir = Join-Path $repoRoot ".runtime\build-cache"
$cachedPyBase = Join-Path $cacheDir "portable-python-3.12-cu126"
New-Item -ItemType Directory -Force -Path $cacheDir | Out-Null

function Run-Cmd([string]$program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $program $($arguments -join ' ')" }
}

Write-Host "============================================================" -ForegroundColor Green
Write-Host "  导出 Quzimu Windows 离线便携整合包" -ForegroundColor Green
Write-Host "  输出目录: $OutDir" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green

# 1. Prepare / reuse cached portable Python 3.12 + CUDA runtime
$cachedPyExe = Join-Path $cachedPyBase "python.exe"
if (-not (Test-Path -LiteralPath $cachedPyExe)) {
    Write-Host "[1/5] 构建可跨机迁移的便携 Python 3.12 + PyTorch CUDA 底座（首次构建后会缓存复用）..." -ForegroundColor Yellow
    $pyArchive = Join-Path $cacheDir "cpython-3.12.9-win64.tar.gz"
    if (-not (Test-Path -LiteralPath $pyArchive)) {
        $url = if ($GitHubProxy) { "$($GitHubProxy.TrimEnd('/'))/$PythonArchiveUrl" } else { $PythonArchiveUrl }
        Run-Cmd 'curl.exe' @('-fL', '--retry', '3', '-C', '-', '--output', "$pyArchive.part", $url)
        Move-Item -LiteralPath "$pyArchive.part" -Destination $pyArchive -Force
    }
    $tmpExtract = Join-Path $cacheDir "py-extract"
    if (Test-Path -LiteralPath $tmpExtract) { Remove-Item -LiteralPath $tmpExtract -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $tmpExtract | Out-Null
    Run-Cmd 'tar.exe' @('-xzf', $pyArchive, '-C', $tmpExtract)
    Move-Item -LiteralPath (Join-Path $tmpExtract "python") -Destination $cachedPyBase -Force
    Remove-Item -LiteralPath $tmpExtract -Recurse -Force

    $localTorch = Get-ChildItem -Path (Join-Path $repoRoot ".runtime\wheels\torch-2.7.1*cu126*cp312*.whl") -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($localTorch) {
        Write-Host "  -> 复用本地缓存 PyTorch wheel: $($localTorch.Name)" -ForegroundColor Cyan
        Run-Cmd $cachedPyExe @('-m', 'pip', 'install', '--no-cache-dir', '--disable-pip-version-check', $localTorch.FullName, 'torchvision==0.22.1', '--index-url', 'https://download.pytorch.org/whl/cu126')
    } else {
        Run-Cmd $cachedPyExe @('-m', 'pip', 'install', '--no-cache-dir', '--disable-pip-version-check', 'torch==2.7.1', 'torchvision==0.22.1', '--index-url', 'https://download.pytorch.org/whl/cu126')
    }
} else {
    Write-Host "[1/5] 复用已缓存的便携 Python 底座，同步最新 requirements.txt ..." -ForegroundColor Yellow
}

$reqArgs = @('-m', 'pip', 'install', '--no-cache-dir', '--disable-pip-version-check', '-r', (Join-Path $repoRoot "requirements.txt"))
if ($PypiIndex) { $reqArgs += @('-i', $PypiIndex) }
Run-Cmd $cachedPyExe $reqArgs

# 2. Assemble clean output folder
Write-Host "[2/5] 组装便携包目录结构 ..." -ForegroundColor Yellow
if (Test-Path -LiteralPath $OutDir) { Remove-Item -LiteralPath $OutDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $OutDir, (Join-Path $OutDir "app\current"), (Join-Path $OutDir "launcher"), (Join-Path $OutDir ".runtime"), (Join-Path $OutDir "data") | Out-Null

# Copy portable Python via robocopy (fast, clean, skips __pycache__)
$rc = & robocopy $cachedPyBase (Join-Path $OutDir "python") /MIR /XD __pycache__ /NFL /NDL /NJH /NJS /NC /NS
if ($LASTEXITCODE -ge 8) { throw "Robocopy python failed with code $LASTEXITCODE" }

# Copy business code into app\current
Copy-Item -LiteralPath (Join-Path $repoRoot "quzimu") -Destination (Join-Path $OutDir "app\current\quzimu") -Recurse -Force
Get-ChildItem -Path (Join-Path $OutDir "app\current\quzimu") -Directory -Recurse -Filter "__pycache__" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Copy-Item -LiteralPath (Join-Path $repoRoot "requirements.txt") -Destination (Join-Path $OutDir "app\current\requirements.txt") -Force
Copy-Item -LiteralPath (Join-Path $repoRoot "launcher\supervisor.py") -Destination (Join-Path $OutDir "launcher\supervisor.py") -Force
Copy-Item -LiteralPath (Join-Path $repoRoot "launcher\write_windows_scripts.py") -Destination (Join-Path $OutDir "launcher\write_windows_scripts.py") -Force
Copy-Item -LiteralPath (Join-Path $repoRoot "README.md") -Destination (Join-Path $OutDir "README.md") -Force

# 3. Copy ONLY clean required models & FFmpeg (excluding QA videos/logs)
if (-not $SkipModels) {
    Write-Host "[3/5] 拷贝纯净模型与 FFmpeg（自动跳过测试视频与临时日志）..." -ForegroundColor Yellow
    $srcRuntime = Join-Path $repoRoot ".runtime"
    $dstRuntime = Join-Path $OutDir ".runtime"

    # OCR
    if (Test-Path -LiteralPath "$srcRuntime\ocr") {
        New-Item -ItemType Directory -Force -Path "$dstRuntime\ocr" | Out-Null
        foreach ($f in @("ch_PP-OCRv4_det_server.onnx", "ch_PP-OCRv4_det_mobile.onnx")) {
            $p = Join-Path "$srcRuntime\ocr" $f
            if (Test-Path -LiteralPath $p) { Copy-Item -LiteralPath $p -Destination (Join-Path "$dstRuntime\ocr" $f) -Force }
        }
    }

    # MiniMax-Remover (6 required files only)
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
        Write-Host "  -> 打包 MiniMax-Remover 主引擎（6 个必需文件）" -ForegroundColor Cyan
        foreach ($rel in $mmFiles) {
            $dst = Join-Path "$dstRuntime\minimax-remover" $rel
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dst) | Out-Null
            Copy-Item -LiteralPath (Join-Path "$srcRuntime\minimax-remover" $rel) -Destination $dst -Force
        }
    }

    # Optional fallback engines (ProPainter + Big-LaMa)
    if ($IncludeFallback -or -not $hasMinimax) {
        if (Test-Path -LiteralPath "$srcRuntime\propainter") {
            Write-Host "  -> 打包 ProPainter 备选引擎" -ForegroundColor Cyan
            $null = & robocopy "$srcRuntime\propainter" "$dstRuntime\propainter" /MIR /XD .git __pycache__ inputs results /NFL /NDL /NJH /NJS /NC /NS
            if ($LASTEXITCODE -ge 8) { throw "Robocopy propainter failed" }
        }
        if (Test-Path -LiteralPath "$srcRuntime\lama\big-lama.pt") {
            New-Item -ItemType Directory -Force -Path "$dstRuntime\lama" | Out-Null
            Copy-Item -LiteralPath "$srcRuntime\lama\big-lama.pt" -Destination "$dstRuntime\lama\big-lama.pt" -Force
        }
    }

    # FFmpeg
    $ffBin = Get-ChildItem -Path "$srcRuntime\ffmpeg\*\bin\ffmpeg.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $ffBin -and (Test-Path -LiteralPath "$srcRuntime\ffmpeg\bin\ffmpeg.exe")) {
        $ffBin = Get-Item -LiteralPath "$srcRuntime\ffmpeg\bin\ffmpeg.exe"
    }
    if ($ffBin) {
        Write-Host "  -> 打包 FFmpeg / FFprobe" -ForegroundColor Cyan
        New-Item -ItemType Directory -Force -Path "$dstRuntime\ffmpeg\bin" | Out-Null
        foreach ($exeName in @("ffmpeg.exe", "ffprobe.exe")) {
            $exeSrc = Join-Path $ffBin.DirectoryName $exeName
            if (Test-Path -LiteralPath $exeSrc) { Copy-Item -LiteralPath $exeSrc -Destination "$dstRuntime\ffmpeg\bin\$exeName" -Force }
        }
    }
} else {
    Write-Host "[3/5] 已指定 -SkipModels，跳过模型拷贝。" -ForegroundColor DarkGray
}

# 4. Generate Windows one-click scripts
Write-Host "[4/5] 生成一键启动、防火墙放行与开机自启脚本 ..." -ForegroundColor Yellow
$outPy = Join-Path $OutDir "python\python.exe"
Run-Cmd $outPy @(
    (Join-Path $OutDir "launcher\write_windows_scripts.py"),
    '--target', $OutDir,
    '--port', "$Port",
    '--host', '0.0.0.0',
    '--admin-password', $AdminPassword,
    '--github-proxy', $GitHubProxy
)

# 5. Smoke-check portable bundle
Write-Host "[5/5] 校验便携包可独立启动 ..." -ForegroundColor Yellow
$env:QUZIMU_HOME = $OutDir
$env:PYTHONPATH = Join-Path $OutDir "app\current"
Run-Cmd $outPy @('-c', 'from quzimu import __version__; from quzimu.repair import cuda_status, subtitle_detector_installed; print("Bundle OK -> v" + __version__, "OCR:", subtitle_detector_installed(), "CUDA:", cuda_status().get("ready"))')

if ($CreateZip) {
    $ver = (& $outPy -c "from quzimu import __version__; print(__version__)").Trim()
    $zipOut = Join-Path (Split-Path -Parent $OutDir) "Quzimu-Windows-Portable-v$ver.zip"
    Write-Host "正在压缩为 $zipOut ..." -ForegroundColor Cyan
    if (Test-Path -LiteralPath $zipOut) { Remove-Item -LiteralPath $zipOut -Force }
    Run-Cmd 'tar.exe' @('-a', '-c', '-f', $zipOut, '-C', (Split-Path -Parent $OutDir), (Split-Path -Leaf $OutDir))
    Write-Host "压缩包已生成: $zipOut" -ForegroundColor Green
}

Write-Host ""
Write-Host "便携整合包已就绪: $OutDir" -ForegroundColor Green
Write-Host "直接拷贝到公司 Windows GPU 电脑后，双击「放行局域网防火墙.bat」和「启动去字幕服务端.bat」即可使用！" -ForegroundColor White
