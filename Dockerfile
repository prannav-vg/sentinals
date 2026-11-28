# ---- Sentinel backend image: used by BOTH the API and the camera pipeline ----
FROM python:3.11-slim

# system libraries OpenCV needs inside Linux
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# CPU-only PyTorch first (much smaller than the default GPU build)
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu

# install Python libraries (copied alone first so Docker caches this slow step)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# copy the code
COPY app ./app
COPY api ./api
COPY tools ./tools
COPY config.yaml tracker.yaml ./
# the YOLO weights, if you have them locally (otherwise downloaded on first run)
COPY yolov8n.p[t] ./

ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
