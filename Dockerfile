# Recipes Manager Recommender Dockerfile
# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

# Use multi-stage build for smaller final image
FROM docker.io/python:3.15.2-alpine AS builder

LABEL maintainer="ottenwbe.public@gmail.com"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_APP="recipes_recommender.app" \
    FLASK_ENV="production" \
    PYTHONPATH="/app/src"

# Install build dependencies
RUN apk add --no-cache --virtual .build-deps \
    gcc \
    musl-dev \
    libffi-dev \
    openssl-dev

# Create a non-root user for security
RUN adduser -D recommender
WORKDIR /app

# Copy requirements and compile
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Final runtime image
FROM docker.io/python:3.15.2-alpine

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
COPY --chown=recommender:recommender oidc/ ./oidc/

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
# Use `python -m gunicorn` so the service does not depend on the gunicorn
# console script being present/executable on PATH.
ENTRYPOINT ["sh", "-c", "exec python -m gunicorn --bind 0.0.0.0:5000 --workers ${RECOMMENDER_GUNICORN_WORKERS:-1} --threads 4 --timeout 30 --graceful-timeout 10 recipes_recommender.app:app"]
