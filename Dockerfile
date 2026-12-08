# ==============================================================================
# NewsLens India — Backend Production Dockerfile
# Multi-stage, non-root, pinned base image, optimized layer caching
# ==============================================================================

# ------------------------------------------------------------------------------
# Stage 1: Dependency Builder
# ------------------------------------------------------------------------------
FROM python:3.12-slim-bookworm AS builder

# Set build environment flags
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

# Install minimal build tools for compiling C extensions (if required)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    libffi-dev \
    && rm -rf /var/lib/apt/lists/*

# Create dedicated virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy and install production dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ------------------------------------------------------------------------------
# Stage 2: Minimal Production Runtime
# ------------------------------------------------------------------------------
FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    NEWSLENS_DB_PATH="/app/data/newslens.db" \
    NEWSLENS_FACT_CHECKS_PATH="/app/data/fact_checks.json" \
    APP_ENV="production"

# Install runtime utilities (curl for healthcheck, sqlite3 for diagnostic inspections)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    sqlite3 \
    && rm -rf /var/lib/apt/lists/*

# Create unprivileged application user and group (UID/GID 10001)
RUN groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -s /bin/false -M appuser

WORKDIR /app

# Copy virtual environment from builder stage
COPY --from=builder /opt/venv /opt/venv

# Create required directories with correct ownership
RUN mkdir -p /app/data /app/data/backups /app/models /app/backend /app/src /app/scripts && \
    chown -R appuser:appgroup /app

# Copy application code and ML model artifacts
COPY --chown=appuser:appgroup backend /app/backend
COPY --chown=appuser:appgroup src /app/src
COPY --chown=appuser:appgroup scripts /app/scripts
COPY --chown=appuser:appgroup models/classifier.joblib /app/models/
COPY --chown=appuser:appgroup models/tfidf_vectorizer.joblib /app/models/
COPY --chown=appuser:appgroup models/evaluation_metrics.json /app/models/
COPY --chown=appuser:appgroup models/manifest.json /app/models/
COPY --chown=appuser:appgroup data/fact_checks.json /app/data/fact_checks.json

# Switch to non-root user
USER appuser:appgroup

# Define persistent storage volume for SQLite WAL database
VOLUME ["/app/data"]

# Internal API port
EXPOSE 8000

# Container healthcheck using liveness probe
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/api/v1/health || exit 1

# Support graceful termination
STOPSIGNAL SIGTERM

# Production ASGI server with graceful shutdown drain
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "15"]
