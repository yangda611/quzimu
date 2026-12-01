ARG BASE_IMAGE=docker.m.daocloud.io/library/python:3.12-slim
FROM ${BASE_IMAGE}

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

COPY quzimu /app/quzimu
COPY launcher /app/launcher
RUN mkdir -p /app/app /app/data

# Expose bundled CUDA 12.6 / cuDNN 9 shared libraries so onnxruntime-gpu uses CUDAExecutionProvider cleanly.
ENV NVIDIA_LIBS="/usr/local/lib/python3.12/site-packages/nvidia"
ENV LD_LIBRARY_PATH="${NVIDIA_LIBS}/cudnn/lib:${NVIDIA_LIBS}/cublas/lib:${NVIDIA_LIBS}/cuda_runtime/lib:${NVIDIA_LIBS}/cufft/lib:${NVIDIA_LIBS}/curand/lib:${NVIDIA_LIBS}/cusolver/lib:${NVIDIA_LIBS}/cusparse/lib:${NVIDIA_LIBS}/nvjitlink/lib:/usr/local/lib/python3.12/site-packages/torch/lib:${LD_LIBRARY_PATH}"

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8765/api/health >/dev/null || exit 1

CMD ["python", "/app/launcher/supervisor.py", "--home", "/app", "--host", "0.0.0.0", "--port", "8765"]
