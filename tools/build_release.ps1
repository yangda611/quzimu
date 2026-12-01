<#
.SYNOPSIS
    构建轻量级业务更新包（< 1 MB）与 latest.json 清单
.DESCRIPTION
    仅打包 quzimu 业务代码、requirements.txt 与守护脚本（不包含 PyTorch 与 AI 模型），
    可直接上传至 GitHub Releases、对象存储、内网共享目录，或在网页「上传离线更新包」一键更新。
#>
param(
    [string]$Version = "",
    [string]$Notes = "",
    [string]$DownloadBaseUrl = "",
    [string]$OutDir = ""
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $OutDir) { $OutDir = Join-Path $repoRoot "dist\releases" }
$OutDir = [System.IO.Path]::GetFullPath($OutDir)
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

if (-not $Version) {
    $initContent = Get-Content -LiteralPath (Join-Path $repoRoot "quzimu\__init__.py") -Raw -Encoding UTF8
    if ($initContent -match '__version__\s*=\s*["'']([^"'']+)["'']') {
        $Version = $Matches[1].Trim()
    } else {
        throw "无法从 quzimu/__init__.py 解析 __version__"
    }
}
$Version = $Version.TrimStart('v', 'V')

$zipName = "quzimu-app-v$Version.zip"
$zipPath = Join-Path $OutDir $zipName
$shaPath = "$zipPath.sha256"
$manifestOut = Join-Path $OutDir "latest.json"

$stage = Join-Path $OutDir "_stage_v$Version"
if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
New-Item -ItemType Directory -Force -Path $stage, (Join-Path $stage "launcher") | Out-Null

Copy-Item -LiteralPath (Join-Path $repoRoot "quzimu") -Destination (Join-Path $stage "quzimu") -Recurse -Force
Get-ChildItem -Path (Join-Path $stage "quzimu") -Directory -Recurse -Filter "__pycache__" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Copy-Item -LiteralPath (Join-Path $repoRoot "requirements.txt") -Destination (Join-Path $stage "requirements.txt") -Force
if (Test-Path -LiteralPath (Join-Path $repoRoot "launcher\supervisor.py")) {
    Copy-Item -LiteralPath (Join-Path $repoRoot "launcher\supervisor.py") -Destination (Join-Path $stage "launcher\supervisor.py") -Force
}

$publishedAt = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
$innerManifest = [ordered]@{
    version      = $Version
    published_at = $publishedAt
    notes        = $Notes
} | ConvertTo-Json -Depth 4
[System.IO.File]::WriteAllText((Join-Path $stage "manifest.json"), $innerManifest, [System.Text.UTF8Encoding]::new($false))

if (Test-Path -LiteralPath $zipPath) { Remove-Item -LiteralPath $zipPath -Force }
Compress-Archive -Path "$stage\*" -DestinationPath $zipPath -CompressionLevel Optimal
Remove-Item -LiteralPath $stage -Recurse -Force

$sha256 = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
[System.IO.File]::WriteAllText($shaPath, "$sha256  $zipName`n", [System.Text.UTF8Encoding]::new($false))

$dlUrl = if ($DownloadBaseUrl) { "$($DownloadBaseUrl.TrimEnd('/'))/$zipName" } else { $zipName }
$latestJson = [ordered]@{
    version      = $Version
    tag          = "v$Version"
    published_at = $publishedAt
    notes        = $Notes
    download_url = $dlUrl
    sha256       = $sha256
    bytes        = (Get-Item -LiteralPath $zipPath).Length
} | ConvertTo-Json -Depth 4
[System.IO.File]::WriteAllText($manifestOut, $latestJson, [System.Text.UTF8Encoding]::new($false))

$sizeKb = [Math]::Round(((Get-Item -LiteralPath $zipPath).Length / 1KB), 1)
Write-Host "[OK] 轻量更新包已生成: $zipPath ($sizeKb KB)" -ForegroundColor Green
Write-Host "[OK] SHA-256:          $sha256" -ForegroundColor Cyan
Write-Host "[OK] 更新清单已生成:   $manifestOut" -ForegroundColor Green
