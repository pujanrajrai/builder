# syntax=docker/dockerfile:1.7
ARG PYTHON_VERSION=3.12

FROM python:${PYTHON_VERSION}-slim AS python-base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"
WORKDIR /app

# ---------- builder: resolve deps with uv (cached) ----------
FROM python-base AS builder
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
RUN uv venv /opt/venv
COPY requirements/ /tmp/requirements/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install -r /tmp/requirements/local.txt

# ---------- runtime: code is bind-mounted, autoreload ----------
FROM python-base AS runtime
COPY --from=builder /opt/venv /opt/venv
COPY --chmod=755 docker/local/django/entrypoint.sh /entrypoint.sh
COPY --chmod=755 docker/local/django/start.sh /start.sh
EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]
CMD ["/start.sh"]
