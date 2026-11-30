param([switch]$SkipCuda)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$python = Join-Path $root '.venv\Scripts\python.exe'

function Run($program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $program $arguments" }
}

function Get-Pinned($url, $path, $digest) {
    if ((Test-Path -LiteralPath $path) -and (Get-FileHash -LiteralPath $path).Hash -eq $digest) { return }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $path) | Out-Null
    $partial = "$path.part"
    Run 'curl.exe' @('-fL', '--retry', '2', '--silent', '--show-error', '--output', $partial, $url)
    if ((Get-FileHash -LiteralPath $partial).Hash -ne $digest) { throw "Checksum mismatch: $url" }
    Move-Item -LiteralPath $partial -Destination $path -Force
}

if (-not (Test-Path -LiteralPath $python)) { Run 'py' @('-3.12', '-m', 'venv', '.venv') }
Run $python @('-m', 'pip', 'install', '-r', 'requirements.txt')
$runtime = Join-Path $root '.runtime'
New-Item -ItemType Directory -Force -Path $runtime | Out-Null
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue) -or -not (Get-Command ffprobe -ErrorAction SilentlyContinue)) {
    $existing = Get-ChildItem -Path "$runtime\ffmpeg\*\bin\ffprobe.exe" -ErrorAction SilentlyContinue
    if (-not $existing) {
        $archive = Join-Path $runtime 'ffmpeg.zip'
        Run 'curl.exe' @('-fL', '--retry', '2', '--silent', '--show-error', '--output', $archive, 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip')
        Expand-Archive -LiteralPath $archive -DestinationPath (Join-Path $runtime 'ffmpeg') -Force
    }
}
if (-not $SkipCuda) {
    Run $python @('-m', 'pip', 'install', 'torch==2.7.1', 'torchvision==0.22.1', '--index-url', 'https://download.pytorch.org/whl/cu126')
    $propainter = Join-Path $runtime 'propainter'
    if (-not (Test-Path -LiteralPath (Join-Path $propainter 'model\propainter.py'))) {
        Run 'git' @('clone', '--depth', '1', 'https://github.com/sczhou/ProPainter.git', $propainter)
    }
    $ppWeights = 'https://github.com/sczhou/ProPainter/releases/download/v0.1.0'
    Get-Pinned "$ppWeights/ProPainter.pth" "$propainter\weights\ProPainter.pth" '12c070c4b48f374c91d8a2a17851140b85c159621080989f9e191bbc18bd6591'
    Get-Pinned "$ppWeights/raft-things.pth" "$propainter\weights\raft-things.pth" 'fcfa4125d6418f4de95d84aec20a3c5f4e205101715a79f193243c186ac9a7e1'
    Get-Pinned "$ppWeights/recurrent_flow_completion.pth" "$propainter\weights\recurrent_flow_completion.pth" '22939a1a7900da878dbe1ccd011d646b1bfb30b8290039d8ff0e0c2fefbfd283'
    Get-Pinned 'https://github.com/enesmsahin/simple-lama-inpainting/releases/download/v0.1.0/big-lama.pt' "$runtime\lama\big-lama.pt" '7ba7aa7ac37a4d41fdbbeba3a2af7ead18058552997e3a3cd1a3b2210c9e6b4c'
    $ocrServer = 'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv4/det/ch_PP-OCRv4_det_server.onnx'
    Get-Pinned $ocrServer "$runtime\ocr\ch_PP-OCRv4_det_server.onnx" 'cfa39a3f298f6d3fc71789834d15da36d11a6c59b489fc16ea4733728012f786'
    $ocr = 'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv4/det/ch_PP-OCRv4_det_mobile.onnx'
    Get-Pinned $ocr "$runtime\ocr\ch_PP-OCRv4_det_mobile.onnx" 'd2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9'
    Run $python @('-c', 'from quzimu.repair import ProPainter; print(next(ProPainter().model.parameters()).device)')
}
Write-Output 'Start: .\.venv\Scripts\python.exe -m quzimu'
