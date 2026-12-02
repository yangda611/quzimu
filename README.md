# 去字幕工作台（Quzimu）

一个运行在本机或 GPU 主机上的视频去字幕工作台，支持 **TikTok 播放源下载**、**本地 MP4 导入**、**PP-OCRv4 自动字幕检测** 与 **NVIDIA CUDA 视频修复**。素材与任务队列全部保存在本地，默认仅监听 `127.0.0.1:8765`。

---

## 核心功能

- **多来源输入**：粘贴 TikTok 单条视频链接（支持主站链接及 `vm.tiktok.com` / `vt.tiktok.com` 短链）下载播放源，或直接上传本地 MP4。
- **双检测模式**：
  - **全画面自动检测（默认）**：基于 PP-OCRv4 逐帧自动识别清晰且连续出现的中英文字幕、移位字幕及顶部固定水印（含半透明底条），无需手动框选。
  - **手动框选区域**：支持在预览画面上拖拽或按百分比微调选区，最多添加 6 个选区，结合 OCR 自动贴合文字行。
- **双 CUDA 修复引擎自动选择**（强制使用 NVIDIA GPU，不回退 CPU）：
  - **首选引擎 `MiniMax-Remover CUDA`**：基于 Wan2.1 3D 因果 VAE + 1.3B DiT；推理阶段在 CPU/GPU 间自动分段卸载，峰值显存约 2.9 GB，8 GB 显存显卡也可稳定运行。只要 `.runtime/minimax-remover` 模型文件齐全即自动启用。
  - **备选引擎 `ProPainter + Big-LaMa CUDA`**：光流传播 + Big-LaMa 关键帧修复；未部署 MiniMax-Remover 时自动回退到此引擎。
- **持久化任务队列**：SQLite WAL 持久化下载与修复两条队列，支持取消、重试与服务重启后自动恢复。

---

## 运行环境要求

| 项目 | 要求 |
| --- | --- |
| **操作系统** | Windows 10 / 11（64 位，提供一键脚本）；Linux / WSL2（支持 Docker 或手动 Python 部署） |
| **显卡（必需）** | 支持 CUDA 12.6 的 NVIDIA 独立显卡，**建议显存 ≥ 8 GB**（如 RTX 3060 / 3060 Ti / 4060 及以上） |
| **显卡驱动** | 已安装最新版 NVIDIA 官方驱动，终端运行 `nvidia-smi` 可正常显示显卡信息 |
| **Python** | **Python 3.12**（Windows 一键脚本依赖 `py -3.12`，请勿仅安装 3.13 或 3.11） |
| **其他工具** | `Git`、Windows 自带 `curl.exe`（或 Docker + NVIDIA Container Toolkit） |
| **磁盘空间** | 建议预留 **12–15 GB** 可用空间（虚拟环境与 PyTorch CUDA 约 6 GB + 模型权重 0.5–3.2 GB + 视频缓存） |

> 仅使用下载/导入功能而不需要去字幕修复时，可不安装 CUDA 模型（见下方 `-SkipCuda` 说明）。

---

## 在其他电脑上安装

根据目标电脑的环境与网络情况，任选以下一种方式部署：

- [方式零：Windows 局域网服务端一键部署与自动更新（推荐，免装 Python/Git）](#方式零windows-局域网服务端一键部署与自动更新推荐免装-pythongit)
- [方式一：Windows 新电脑开发态安装（`tools/setup.ps1`）](#方式一windows-新电脑全新安装推荐)
- [方式二：从现有电脑快速迁移（免重复下载模型）](#方式二从现有电脑快速迁移免重复下载模型)
- [方式三：Docker + NVIDIA GPU 部署（Linux / WSL2）](#方式三docker--nvidia-gpu-部署linux--wsl2)

---

### 方式零：Windows 局域网服务端一键部署与自动更新（推荐，免装 Python/Git）

适合将项目部署到公司一台 Windows GPU 电脑上，让局域网同事直接通过浏览器访问，并支持在网页内**一键热更新业务代码（< 1 MB，不重复下载 PyTorch 与 AI 模型）**与失败自动回滚。

#### A. 从当前开发机导出「离线便携整合包」（新电脑完全免下载）

在已装好模型的开发机项目根目录运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/build_portable.ps1 -CreateZip
```

- 脚本会自动拉取并缓存独立可移植 Python 3.12（`python-build-standalone`，完全不写死绝对路径，可任意跨机拷贝）、安装依赖，并仅拷贝纯净的模型与 FFmpeg（自动跳过测试视频和本地 `data/`）。
- 将生成的 `dist/Quzimu-Windows-Portable/` 拷贝到公司新 Windows GPU 电脑后：
  1. 首次双击 **`放行局域网防火墙.bat`**（自动添加 TCP `8765` 入站规则）。
  2. 双击 **`启动去字幕服务端.bat`** 启动守护托管模式，终端会打印公司局域网访问地址（如 `http://192.168.1.88:8765`）。
  3. 如需后台无黑框运行并开机自启，双击 **`安装开机自启.bat`** 与 **`后台静默启动.vbs`**；停止时双击 **`停止服务.bat`**。

#### B. 新 Windows 电脑「联网一键部署」（免预先安装 Python 3.12 与 Git）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/deploy_windows.ps1 -InstallDir D:\QuzimuServer -ConfigureFirewall
```

- 自动下载独立便携版 Python 3.12、PyTorch CUDA 12.6、FFmpeg、PP-OCRv4 以及 **MiniMax-Remover 主引擎**（默认启用清华 PyPI 与 `hf-mirror.com` 国内镜像）。
- 如直连 GitHub 较慢，可附加 `-GitHubProxy "https://gh-proxy.com/"`；如需预配局域网管理员口令，可附加 `-AdminPassword "你的口令"`。

#### C. 发布新版本与网页「一键更新」

1. **发布新版本**（二选一）：
   - **GitHub Releases 自动发布**：修改 `quzimu/__init__.py` 中的 `__version__` 后打 tag 推送（`git tag v1.0.1 && git push origin v1.0.1`），`.github/workflows/release.yml` 会自动跑单测并发布 `< 1 MB` 的 `quzimu-app-v1.0.1.zip` 与 `latest.json`。
   - **本地打包离线更新包 / 内网共享源**：运行 `powershell -NoProfile -ExecutionPolicy Bypass -File tools/build_release.ps1 -Notes "本次更新说明"`，生成 `dist/releases/quzimu-app-v*.zip` 与 `latest.json`。
2. **在网页内一键更新**：
   - 进入左侧 **「团队队列监控」→「局域网服务端与一键更新」** 面板（服务器本机 `127.0.0.1` 访问免密；局域网其他电脑需点击「管理员解锁」输入管理口令）。
   - 点击 **「检查更新」→「一键更新并重启」**，或点击 **「上传离线更新包 (.zip)」**；如遇同事正在处理视频，系统会自动等待当前任务完成后平滑切换并重启，启动失败会自动回滚到上一版本。
   - 在 **「更新源配置」** 中可随时配置 GitHub 镜像加速前缀、自定义 `latest.json` URL 或公司局域网共享路径（如 `\\192.168.1.10\share\quzimu\latest.json`）。

---

### 方式一：Windows 新电脑全新安装（推荐）

#### 第 1 步：安装基础依赖

1. 安装 **Python 3.12（64 位）**：从 [python.org](https://www.python.org/downloads/release/python-31210/) 下载安装，安装时勾选 **Add python.exe to PATH** 与 **Install py launcher**。
2. 安装 **Git for Windows**：从 [git-scm.com](https://git-scm.com/download/win) 下载安装。
3. 安装或更新 **NVIDIA 显卡驱动**。
4. 打开 PowerShell 验证基础环境正常：

```powershell
py -3.12 --version
git --version
nvidia-smi
```

#### 第 2 步：获取代码

```powershell
git clone https://github.com/yangda611/quzimu.git
cd quzimu
```

#### 第 3 步：运行一键安装脚本

在项目根目录的 PowerShell 中执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/setup.ps1
```

该脚本会自动完成以下工作：
1. 创建 `.venv`（Python 3.12 虚拟环境）并安装 `requirements.txt` 中的依赖。
2. 若系统未安装 `ffmpeg` / `ffprobe`，自动下载解压到 `.runtime/ffmpeg/`。
3. 安装 **PyTorch 2.7.1 + torchvision 0.22.1（CUDA 12.6）**。
4. 下载并校验（SHA-256）以下模型到 `.runtime/`：
   - **PP-OCRv4 文本检测**：`ch_PP-OCRv4_det_server.onnx` 与 `ch_PP-OCRv4_det_mobile.onnx`
   - **ProPainter + Big-LaMa 备选修复引擎**：`ProPainter` 代码及 3 个权重文件、`big-lama.pt`
5. 执行一次 CUDA 加载自检。

> 如果目标电脑没有 NVIDIA 显卡、只想体验下载与导入功能，可运行：
> ```powershell
> powershell -NoProfile -ExecutionPolicy Bypass -File tools/setup.ps1 -SkipCuda
> ```

#### 第 4 步（可选，推荐）：安装 MiniMax-Remover 主引擎

> **注意**：`tools/setup.ps1` **不会**自动下载 MiniMax-Remover。跳过此步时，程序会自动使用 `ProPainter + Big-LaMa CUDA` 引擎；若希望获得与开发机一致的 **MiniMax-Remover CUDA** 修复效果，请继续完成本步。

1. 克隆 MiniMax-Remover 代码到 `.runtime/minimax-remover`：

```powershell
git clone --depth 1 https://github.com/zibojia/MiniMax-Remover.git .runtime/minimax-remover
```

2. 下载 HuggingFace 权重（`vae`、`transformer`、`scheduler`，共约 2.6 GB）：

```powershell
.\.venv\Scripts\pip.exe install "huggingface_hub[cli]"
# 如国内访问 HuggingFace 较慢，可先设置镜像：
# $env:HF_ENDPOINT = "https://hf-mirror.com"
.\.venv\Scripts\huggingface-cli.exe download zibojia/minimax-remover --include "vae/*" "transformer/*" "scheduler/*" --local-dir .runtime/minimax-remover
```

3. 确认 `.runtime/minimax-remover` 下包含以下 6 个必需文件：

```text
.runtime/minimax-remover/
├── transformer_minimax_remover.py
├── scheduler/
│   └── scheduler_config.json
├── transformer/
│   ├── config.json
│   └── diffusion_pytorch_model.safetensors
└── vae/
    ├── config.json
    └── diffusion_pytorch_model.safetensors
```

#### 第 5 步：启动工作台

```powershell
.\.venv\Scripts\python.exe -m quzimu
```

打开浏览器访问 `http://127.0.0.1:8765`。页面左下角显示 **CUDA 可用** 即表示安装成功。

---

### 方式二：从现有电脑快速迁移（免重复下载模型）

`.runtime/` 目录被 `.gitignore` 忽略，不会随 `git clone` 同步。如果目标电脑网络访问 GitHub / HuggingFace / PyTorch 较慢，可直接从已装好的电脑拷贝模型文件。

#### 1. 需要拷贝的目录

从旧电脑项目目录中打包以下子目录（**仅拷贝需要的模型，不必拷贝 `.runtime/` 下的测试视频和日志**）：

- `.runtime/ocr/`（约 113 MB，必需）
- `.runtime/minimax-remover/`（约 2.7 GB，推荐；只需保留上述 6 个必需文件即可）
- `.runtime/propainter/`（约 190 MB，备选引擎，如已装 MiniMax-Remover 可选）
- `.runtime/lama/`（约 196 MB，备选引擎，如已装 MiniMax-Remover 可选）
- `.runtime/ffmpeg/`（仅同为 Windows 时拷贝，可省去下载 FFmpeg）

> **切勿拷贝 `.venv/` 目录**（Python 虚拟环境包含旧电脑的绝对路径，跨机拷贝会导致无法运行），也不要把旧电脑的 `data/server.lock` 拷过去。

#### 2. 在新电脑上还原并重建 Python 环境

```powershell
git clone https://github.com/yangda611/quzimu.git
cd quzimu
# 将上面打包的模型目录解压放入当前项目的 .runtime/ 下

# 如果已完整拷贝 ocr + propainter + lama，直接运行 setup.ps1 会自动跳过已校验通过的文件：
powershell -NoProfile -ExecutionPolicy Bypass -File tools/setup.ps1

# 或者如果只拷贝了 ocr + minimax-remover（不打算下载 ProPainter/LaMa），可手动建环境：
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cu126 torch==2.7.1 torchvision==0.22.1
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

完成后运行 `.\.venv\Scripts\python.exe -m quzimu` 即可启动。

---

### 方式三：Docker + NVIDIA GPU 部署（推荐：公开镜像仓库直拉，新机免 Git / 免构建 / 免单独下模型）

项目已提供 [Dockerfile](Dockerfile)、[docker-compose.yml](docker-compose.yml)、[tools/push_docker_image.ps1](tools/push_docker_image.ps1)、[tools/deploy_docker.ps1](tools/deploy_docker.ps1) 与 [tools/export_docker_bundle.ps1](tools/export_docker_bundle.ps1)。默认构建的 **All-in-One 镜像** 已内置 Python 3.12、FFmpeg、PyTorch 2.7.1（CUDA 12.6 + cuDNN 9）、全部 Python 依赖，以及纯净的 **PP-OCRv4 + MiniMax-Remover 模型**，并以 `launcher/supervisor.py` 托管运行：

- **底座、模型与代码三层分离**：[Dockerfile](Dockerfile) 将 PyTorch CUDA、OCR/MiniMax 模型与业务代码拆为独立层（业务代码在最顶层），后续仅改代码重推镜像时只上传/下载几百 KB 增量层；平时业务更新更可直接在网页 **「团队队列监控 → 一键更新并重启」** 秒级热更新（`< 1 MB`），无需重推镜像。
- **新电脑零代码部署**：新电脑只需装好 **NVIDIA 显卡驱动** 与 **Docker Desktop（WSL2）**，完全不需要安装 Git、Python、CUDA Toolkit，也无需 `git clone` 或本机 `docker build`。
- **自动兼容镜像升级**：若以后拉取了更高版本号的镜像，容器启动时会自动用新版刷新 `./app/current`；若 `./app/current` 已通过网页热更新到更高版本，重启容器绝不会回退。

#### A. 开发机推送公开镜像到 Docker 仓库（如阿里云 ACR 个人版）

1. 在阿里云容器镜像服务（ACR 个人版，国内免费直连速度快）或 Docker Hub 创建一个**公开仓库**（例如 `registry.cn-hangzhou.aliyuncs.com/<你的命名空间>/quzimu`），在开发机登录一次：
   ```powershell
   docker login registry.cn-hangzhou.aliyuncs.com
   ```
2. 在项目根目录执行一键构建、推送并生成新机极简部署包：
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File tools/push_docker_image.ps1 -Image "registry.cn-hangzhou.aliyuncs.com/<你的命名空间>/quzimu"
   ```
   脚本会自动校验 `.runtime` 中的 8 个纯净模型文件（忽略测试视频和缓存）、构建 All-in-One 镜像并推送 `:v1.0.0` 与 `:latest`，同时生成约 **5 KB** 的 `dist/Quzimu-Docker-Deploy.zip`。
3. **新电脑上线**：将 `dist/Quzimu-Docker-Deploy.zip` 发给任意装好 NVIDIA 驱动 + Docker Desktop 的新电脑，解压后双击 **`一键部署并启动.bat`**，即自动拉取公开镜像、生成 `.env`（含局域网 IP 与随机管理员口令）、放行防火墙并启动服务。Linux 服务器直接解压后运行 `docker compose pull && docker compose up -d` 即可。

#### B. 离线局域网拷贝或本机源码构建（备选）

- **离线导出给无外网/纯内网新电脑**：
  1. 在开发机运行：
     ```powershell
     powershell -NoProfile -ExecutionPolicy Bypass -File tools/export_docker_bundle.ps1
     ```
  2. 将 `dist/Quzimu-Docker-Bundle/` 拷到公司装有 Docker Desktop（开启 WSL2 + NVIDIA GPU）的 Windows 电脑，双击 **`一键导入并启动Docker.bat`** 即可上线（All-in-One 镜像已内置模型，无需重复拷贝 `.runtime/`）。
- **直接从源码仓库本地构建运行**：
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File tools/deploy_docker.ps1 -Build -ConfigureFirewall
  ```

#### 1. 前置要求

- **Linux**：已安装 NVIDIA 驱动、Docker Engine、Docker Compose 插件以及 [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)。
- **Windows**：已安装 NVIDIA 驱动与开启 WSL2 后端的 Docker Desktop。

验证 Docker 可调用 GPU：

```bash
docker run --rm --gpus all nvidia/cuda:12.6.0-base-ubuntu22.04 nvidia-smi
```

#### 2. 宿主机持久化目录说明

All-in-One 镜像已内置 PP-OCRv4 与 MiniMax-Remover 模型，`docker-compose.yml` 默认仅挂载两个宿主机持久化目录：

```yaml
volumes:
  - ./data:/app/data   # SQLite 任务库、日志与视频素材
  - ./app:/app/app     # 网页「一键热更新」落盘目录
```

> 如需构建不含模型的精简镜像，可使用 `docker build --target slim -t quzimu:slim .`，并在 `docker-compose.yml` 中取消 `.runtime/*` 挂载注释以挂载宿主机模型目录。

#### 3. 命令行直接启动（Linux / 手动方式）

```bash
# 拉取公开镜像并后台启动（无需 git clone 和 docker build）
docker compose pull
docker compose up -d

# 如在源码目录本地构建（Dockerfile 默认使用 DaoCloud 基础镜像；海外环境可传 BASE_IMAGE=python:3.12-slim）
docker compose up -d --build
```

查看日志确认启动成功：

```bash
docker compose logs -f quzimu
```

本机访问 `http://127.0.0.1:8765`。

#### 4. 允许局域网其他电脑访问（重要）

服务启用了 `TrustedHostMiddleware`，默认只放行 `localhost`、`127.0.0.1`、`[::1]`。如需通过服务器 IP 或域名访问，请在 `docker-compose.yml` 的 `environment` 中增加 `QUZIMU_HOSTS`（或在命令行设置环境变量）：

```yaml
environment:
  QUZIMU_HOST: "0.0.0.0"
  QUZIMU_PORT: "8765"
  QUZIMU_DATA: "/app/data"
  QUZIMU_HOSTS: "127.0.0.1,localhost,192.168.1.100"
```

---

## 模型文件一览

| 组件 | 本地路径 | 体积 | 说明 |
| --- | --- | ---: | --- |
| **PP-OCRv4 Server（推荐）** | `.runtime/ocr/ch_PP-OCRv4_det_server.onnx` | ~108 MB | 字幕行定位（GPU 加速，启动做 SHA-256 校验） |
| **PP-OCRv4 Mobile（回退）** | `.runtime/ocr/ch_PP-OCRv4_det_mobile.onnx` | ~4.5 MB | Server 缺失或不可用时自动回退（做 SHA-256 校验） |
| **MiniMax-Remover（主引擎）** | `.runtime/minimax-remover/` | ~2.6 GB | Wan2.1 VAE + 1.3B DiT，存在时优先启用 |
| **ProPainter（备选引擎）** | `.runtime/propainter/` | ~190 MB | 代码 + 3 个 `.pth` 权重（做 SHA-256 校验） |
| **Big-LaMa（备选引擎）** | `.runtime/lama/big-lama.pt` | ~196 MB | 与 ProPainter 配合使用（做 SHA-256 校验） |

---

## 使用流程

1. **添加视频**：在「添加视频」区粘贴有权处理的 TikTok 单条视频链接加入下载队列，或点击「导入本地 MP4」直接上传。
2. **提交去字幕任务**：视频状态变为就绪后点击「去除字幕」：
   - 默认使用 **全画面自动检测**，直接点击「加入去字幕队列」即可。
   - 若自动检测未覆盖特殊位置的字幕，可切换到 **手动框选区域**，拖动进度条到出现字幕的画面贴近字幕框选；多处字幕可点击「添加选区」（最多 6 个），无需标注起止时间。
3. **预览与下载**：在「去字幕队列」等待 CUDA 处理完成，即可在线预览对比或下载成品 MP4；失败任务可调整选区后重新提交。

### 输入与效果说明

- **输入限制**：单文件上限 **256 MiB**，分辨率上限约 **1080p**（宽、高均在 32–2560 且总像素 ≤ 2,211,840，宽高需为偶数，帧率 1–120 fps）。
- **TikTok 下载**：优先选择平台播放源，过滤提取器明确标记带水印的下载格式，但不检测画面内已烧录的作者水印；受视频可见性、地区与平台策略影响，失败时建议直接导入本地 MP4。
- **修复效果**：采用 H.264（CRF 17）与 AAC 音频封装，保留原片尺寸、色彩元数据与音轨；对常规高对比度字幕与半透明底条表现良好，但不承诺超大图案贴纸、剧烈遮挡人脸或极端复杂背景完全无残影。

---

## 配置参数与环境变量

启动命令支持以下命令行参数：

```powershell
.\.venv\Scripts\python.exe -m quzimu --host 127.0.0.1 --port 8767
```

也支持通过环境变量配置：

| 变量名 | 默认值 | 说明 |
| --- | --- | --- |
| `QUZIMU_HOST` | `127.0.0.1` | 监听地址（Docker 中默认为 `0.0.0.0`） |
| `QUZIMU_PORT` | `8765` | 监听端口 |
| `QUZIMU_DATA` | `<项目根目录>/data` | SQLite 任务库、锁文件与视频素材存储目录 |
| `QUZIMU_HOSTS` | `localhost,127.0.0.1,[::1]` | 允许访问的 Host 白名单，逗号分隔；局域网/反代访问必配 |
| `QUZIMU_FFMPEG` | 自动探测 | 自定义 `ffmpeg` 可执行文件路径 |
| `QUZIMU_FFPROBE` | 自动探测 | 自定义 `ffprobe` 可执行文件路径 |

---

## 常见问题排查

1. **`py -3.12` 提示找不到命令或版本不对**
   确认已安装 Python 3.12（64 位）及 Python Launcher，或改用实际 3.12 路径手动建虚拟环境：`C:\Path\To\Python312\python.exe -m venv .venv`，再运行 `tools/setup.ps1`。
2. **页面左下角提示 CUDA 不可用或缺少模型**
   - 先运行 `nvidia-smi` 确认驱动正常；
   - 运行 `.\.venv\Scripts\python.exe -c "from quzimu.repair import cuda_status, subtitle_detector_installed; print(cuda_status(), subtitle_detector_installed())"` 查看具体原因（`model_files` / `ffmpeg` / `cuda_unavailable`）。
3. **从另一台电脑通过 IP 访问时返回 `Invalid host header`（HTTP 400）**
   服务默认仅允许本机 Host，需同时设置 `--host 0.0.0.0`（或 `QUZIMU_HOST=0.0.0.0`）以及 `QUZIMU_HOSTS="127.0.0.1,localhost,<本机局域网IP>"`。
4. **启动报错 `This data directory already has an active server.`**
   同一 `QUZIMU_DATA` 目录通过文件锁防止多实例并发写入，请先关闭已运行的 `quzimu` 进程，或指定新的 `QUZIMU_DATA` 目录与 `--port`。
5. **下载模型超时或出现 `Checksum mismatch`**
   网络中断会导致临时文件不完整，直接重新运行 `tools/setup.ps1` 会自动断点重下并重新校验；若无法直连 GitHub / HuggingFace，建议采用[方式二](#方式二从现有电脑快速迁移免重复下载模型)离线拷贝模型。

---

## 工程、安全与验证

- **并发架构**：来源任务为 2 个下载工作线程，修复任务独占 1 个 CUDA 工作线程并常驻复用已加载模型；SQLite WAL 持久化队列，按会话公平调度（单队列全局上限 60、单会话上限 12；并发上传全局上限 4、单会话上限 2）。
- **安全提醒**：当前版本的 Cookie 仅用于区分本机浏览器会话，**不是账号认证系统**。切勿直接将此服务暴露到公网或不受信任的内网；团队/生产部署前请前置公司 SSO、HTTPS、自动清理策略、磁盘配额与监控。
- **单元测试**：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

- **画质冒烟试跑**（详细评估流程见 [docs/quality.md](docs/quality.md)）：

```powershell
.\.venv\Scripts\python.exe -m tools.quality_smoke --directory .runtime/quality-v2
```

- **可选浏览器端到端检查**（需额外安装 `playwright` 并准备 Chrome）：

```powershell
.\.venv\Scripts\python.exe -m tools.quality_smoke --directory .runtime/quality-v2 --fixture-only
.\.venv\Scripts\python.exe -m quzimu --port 8766
# 另开终端运行：
.\.venv\Scripts\python.exe -m tools.browser_smoke
```

- **上游组件与许可**：本项目依赖 [MiniMax-Remover](https://github.com/zibojia/MiniMax-Remover)（权重来自 `zibojia/minimax-remover`）、[ProPainter](https://github.com/sczhou/ProPainter)、[Big-LaMa](https://github.com/enesmsahin/simple-lama-inpainting)、RapidOCR 发布的 PP-OCRv4 ONNX 检测模型、[yt-dlp](https://github.com/yt-dlp/yt-dlp) 及 FFmpeg。商业或团队使用前请分别核查各模型权重与上游代码的适用许可协议。
