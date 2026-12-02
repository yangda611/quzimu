ARG BASE_IMAGE=docker.m.daocloud.io/library/python:3.12-slim

# Stage 1: Heavy runtime dependencies (Python 3.12 + FFmpeg + PyTorch CUDA 12.6 + cuDNN 9)
FROM ${BASE_IMAGE} AS runtime

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    QUZIMU_HOME=/app \
    QUZIMU_IN_DOCKER=1 \
    QUZIMU_HOST=0.0.0.0 \
    QUZIMU_PORT=8765 \
    QUZIMU_DATA=/app/data

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    ca-certificates \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install PyTorch 2.7.1 + torchvision 0.22.1 with bundled CUDA 12.6 + cuDNN 9 runtime libraries.
RUN pip install --no-cache-dir \
    --index-url https://download.pytorch.org/whl/cu126 \
    torch==2.7.1 torchvision==0.22.1

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-wqy-zenhei \
    && rm -rf /var/lib/apt/lists/*

# Expose bundled CUDA 12.6 / cuDNN 9 shared libraries so onnxruntime-gpu uses CUDAExecutionProvider cleanly.
ENV NVIDIA_LIBS="/usr/local/lib/python3.12/site-packages/nvidia"
ENV LD_LIBRARY_PATH="${NVIDIA_LIBS}/cudnn/lib:${NVIDIA_LIBS}/cublas/lib:${NVIDIA_LIBS}/cuda_runtime/lib:${NVIDIA_LIBS}/cufft/lib:${NVIDIA_LIBS}/curand/lib:${NVIDIA_LIBS}/cusolver/lib:${NVIDIA_LIBS}/cusparse/lib:${NVIDIA_LIBS}/nvjitlink/lib:/usr/local/lib/python3.12/site-packages/torch/lib:${LD_LIBRARY_PATH}"

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8765/api/health >/dev/null || exit 1

CMD ["python", "/app/launcher/supervisor.py", "--home", "/app", "--host", "0.0.0.0", "--port", "8765"]

# Stage 2: Slim image without bundled AI models (use --target slim when mounting host .runtime)
FROM runtime AS slim
COPY quzimu /app/quzimu
COPY launcher /app/launcher
RUN mkdir -p /app/app /app/data

# Stage 3 (default): All-in-One image with clean PP-OCRv4 + MiniMax-Remover models baked in
# Models are copied BEFORE app code so code-only updates reuse cached multi-GB layers on push/pull.
FROM runtime AS allinone
COPY .runtime/ocr/ch_PP-OCRv4_det_server.onnx \
     .runtime/ocr/ch_PP-OCRv4_det_mobile.onnx \
     /app/.runtime/ocr/
COPY .runtime/minimax-remover/transformer_minimax_remover.py \
     /app/.runtime/minimax-remover/
COPY .runtime/minimax-remover/scheduler/scheduler_config.json \
     /app/.runtime/minimax-remover/scheduler/
COPY .runtime/minimax-remover/vae/config.json \
     .runtime/minimax-remover/vae/diffusion_pytorch_model.safetensors \
     /app/.runtime/minimax-remover/vae/
COPY .runtime/minimax-remover/transformer/config.json \
     .runtime/minimax-remover/transformer/diffusion_pytorch_model.safetensors \
     /app/.runtime/minimax-remover/transformer/
COPY quzimu /app/quzimu
COPY launcher /app/launcher
RUN mkdir -p /app/app /app/data
