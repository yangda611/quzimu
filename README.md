# 去字幕工作台

一个运行在 Windows 本机的 TikTok 播放源下载与 CUDA 硬字幕修复工作台。素材存在当前电脑；默认只监听 `127.0.0.1`。

## 启动

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/setup.ps1
.\.venv\Scripts\python.exe -m quzimu
```

打开 `http://127.0.0.1:8765`。可用 `--port 8767` 改端口；`QUZIMU_DATA` 可指定存储目录。默认素材与队列存于 `data`。安装需要 Python 3.12、NVIDIA 驱动和数 GB 磁盘空间；`-SkipCuda` 仅安装下载和导入所需组件。

1. 粘贴有权处理的 TikTok 单条视频链接，或直接导入本地 MP4。
2. 来源就绪后点击「去除字幕」，用一个出现字幕的画面把选区贴近目标字幕。不同位置可用「添加选区」再框，最多 6 个；不必标开始、结束时间。自动检测会寻找每帧匹配的文字行并尝试补全更长或换行的字幕，然后由 CUDA 修复。
3. 在去字幕队列预览成品或下载。失败任务可以调整选区后再提交。

下载优先选择平台播放源，排除提取器已明确标记带水印的下载格式，不检测画面内烧录的作者标记。提取受视频可见性、地区和平台改动影响；未找到合适格式时可导入原始 MP4。建议先用短片：当前输入上限 256 MiB、5 分钟、约 1080p。自动判断基于框附近的文字，不会全屏搜索；字幕大幅跳位时可另加选区。修复针对高对比度浅色字幕，采用 CFR 输出；不承诺彩色大字、动态贴纸或复杂背景一定无残影。

## 工程与验证

- 来源任务为两个下载线程，修复任务单独占用一个 CUDA 线程并复用已加载的 STTN。SQLite WAL 持久化两条队列，按会话公平领取；支持取消、重试及重启恢复。队列限制是任务级的，长修复任务不可抢占。
- 浏览器会话相互隔离，不是公司账号认证。不要直接把此版本暴露到内网或公网。上线前接入公司 SSO、HTTPS、保留与清理策略、磁盘配额、监控和授权审查。
- `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` 运行队列、API、素材和修复逻辑测试。画质试跑见 `docs/quality.md`。
- 可选浏览器检查：装 `playwright` 并准备 Chrome，先运行 `.\.venv\Scripts\python.exe -m tools.quality_smoke --directory .runtime/quality-v2 --fixture-only`，启动 `-m quzimu --port 8766` 后运行 `-m tools.browser_smoke`。
- 上游项目：`YaoFANGUK/video-subtitle-remover` 的固定版本模型架构和 STTN checkpoint；RapidOCR 发布的 PP-OCRv4 文本检测 ONNX（首次安装由 `tools/setup.ps1` 下载并检查哈希，推理不联网）；`yt-dlp/yt-dlp` 处理 TikTok 链接。公司使用前分别核查模型权重与上游代码的适用许可。
