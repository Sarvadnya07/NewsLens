# Build the application dependencies and create the ML artifacts from the
# repository's tracked LIAR partitions. The generated models are copied into
# the runtime image; binary Joblib files are not committed to Git.
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./requirements.txt
RUN python -m pip install --prefix=/install -r requirements.txt

COPY src ./src
COPY data/liar ./data/liar
COPY docs ./docs

# Keep training and inference on the same dependency versions in this image.
RUN python -m src.ml.train


FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    HOME=/tmp \
    APP_ENV=production \
    NEWSLENS_DB_PATH=/var/lib/newslens/newslens.db \
    NEWSLENS_FACT_CHECKS_PATH=/app/data/fact_checks.json

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 newslens \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin newslens \
    && mkdir -p /var/lib/newslens /backups \
    && chown -R 10001:10001 /var/lib/newslens /backups

WORKDIR /app

COPY --from=builder /install /usr/local
COPY backend ./backend
COPY scripts ./scripts
COPY src ./src
COPY data/fact_checks.json ./data/fact_checks.json
COPY --from=builder /app/models ./models
COPY --from=builder /app/docs ./docs

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/api/v1/health/ready', timeout=4).read()" || exit 1

# One worker preserves the documented process-local refresh guard and rate limiter.
# The API is not published to the host; Caddy is the only public ingress.
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
