FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONNOUSERSITE=1 \
    FPGA_PUBLIC_MODE=true \
    FPGA_MAX_CONTENT_LENGTH=1048576 \
    FPGA_QUEUE_LIMIT=1 \
    FPGA_RUN_TIMEOUT_SECONDS=300 \
    TMPDIR=/tmp

RUN apt-get update && apt-get install -y --no-install-recommends \
      bash ca-certificates curl graphviz libffi8 libreadline8 libtinfo6 \
    && rm -rf /var/lib/apt/lists/*

ARG OSS_CAD_DATE=2026-12-20
ARG OSS_CAD_VERSION=20261220
ARG OSS_CAD_SHA256=0a72cf8a947889e1852a773f7ae357d2b493005781ddbae2eeda23849d35eb1c
RUN curl -fsSL "https://github.com/YosysHQ/oss-cad-suite-build/releases/download/${OSS_CAD_DATE}/oss-cad-suite-linux-x64-${OSS_CAD_VERSION}.tgz" -o /tmp/oss-cad-suite.tgz \
    && echo "${OSS_CAD_SHA256}  /tmp/oss-cad-suite.tgz" | sha256sum -c - \
    && tar -xzf /tmp/oss-cad-suite.tgz -C /opt \
    && rm /tmp/oss-cad-suite.tgz

ENV PATH="/opt/oss-cad-suite/bin:/opt/oss-cad-suite/lib:${PATH}"
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p outputs/gui_runs && useradd --system --uid 10001 appuser \
    && chown -R appuser:appuser /app/outputs
USER appuser

EXPOSE 10000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','10000')+'/api/health',timeout=3).read()" || exit 1
CMD ["bash", "-lc", "source /opt/oss-cad-suite/environment && ulimit -f 262144 -u 128 -n 256 && exec gunicorn --workers 1 --threads 4 --timeout 360 --bind 0.0.0.0:${PORT:-10000} app:app"]
