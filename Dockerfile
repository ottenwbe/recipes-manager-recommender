# Recipes Manager Recommender Dockerfile
# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

# Use multi-stage build for smaller final image
# Pinned by digest for reproducible builds and supply chain security
# To update: docker pull python:3.15-alpine && docker inspect --format='{{index .RepoDigests 0}}' python:3.15-alpine
FROM docker.io/python:3.15-alpine@sha256:0f9552bb28711333da16915ec146f5e6bb44a7fdac9ced15dc17c2e0206346dd AS builder

LABEL maintainer="ottenwbe.public@gmail.com"

# Install build dependencies
RUN apk add --no-cache --virtual .build-deps \
    gcc \
    musl-dev \
    libffi-dev \
    openssl-dev

WORKDIR /app

# Copy requirements and compile
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Final runtime image
# Pinned by digest for reproducible builds and supply chain security
FROM docker.io/python:3.15-alpine@sha256:0f9552bb28711333da16915ec146f5e6bb44a7fdac9ced15dc17c2e0206346dd

LABEL maintainer="ottenwbe.public@gmail.com"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_APP="recipes_recommender.app" \
    FLASK_ENV="production" \
    PYTHONPATH="/app/src"

# Create non-root user and working directory
RUN adduser -D recommender
WORKDIR /app

# Copy Python packages from builder
COPY --from=builder /usr/local/lib/python3.15/site-packages /usr/local/lib/python3.15/site-packages

# Copy application code
COPY --chown=recommender:recommender src/ ./src/

# Ensure installed scripts are on PATH (also the default in the base image)
ENV PATH=/usr/local/bin:$PATH

# Switch to non-root user
USER recommender

# Expose port
EXPOSE 5000

# Add health check so that docker inspect can monitor the container status
HEALTHCHECK --interval=10s --timeout=5s --start-period=5s --retries=3 \
  CMD wget --no-verbose --tries=1 --spider http://127.0.0.1:5000/health || exit 1

# RECOMMENDER_GUNICORN_WORKERS must stay 1: the in-memory rate limiter and
# catalog cache assume a single worker (see src/recipes_recommender/api/middleware/rate_limit.py).
# We hardcode workers=1 to enforce this constraint and avoid shell injection.
# Use `python -m gunicorn` so the service does not depend on the gunicorn
# console script being present/executable on PATH.
ENTRYPOINT ["python", "-m", "gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "--timeout", "30", "--graceful-timeout", "10", "recipes_recommender.app:app"]
