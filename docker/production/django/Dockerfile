# syntax=docker/dockerfile:1.7
# Multi-stage: deps are built with uv in "builder"; the final image gets only
# the finished virtualenv, code and collected static files. No compilers,
# caches or build tools ship to servers. Used for the dev server AND production.
ARG PYTHON_VERSION=3.12

FROM python:${PYTHON_VERSION}-slim AS python-base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"
WORKDIR /app

# ---------- builder: deps (cached; only re-runs when requirements change) ----------
FROM python-base AS builder
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
RUN uv venv /opt/venv
COPY requirements/ /tmp/requirements/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install -r /tmp/requirements/production.txt \
 # never used at run time: translation sources, other languages (the sites are English), the
 # maps (GIS) module and the packages' own tests. About 20 MB.
 && cd /opt/venv/lib/python*/site-packages \
 && find . -name "*.po" -delete \
 && find . -type d -path "*/locale/*" -prune ! -name "en" ! -name "en_*" -exec rm -rf {} + \
 && rm -rf django/contrib/gis \
 && find . -type d \( -name tests -o -name test \) -prune -exec rm -rf {} + \
 && find . -type d -name __pycache__ -path "*/tests/*" -prune -exec rm -rf {} +

# ---------- assets: compile Tailwind (Node never reaches the final image) ----------
FROM node:22-alpine AS assets
WORKDIR /build/assets
COPY assets/package.json assets/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY assets/tailwind.css ./
COPY templates/sites /build/templates/sites
COPY static/js/siteadmin.js static/js/formbuilder.js static/js/formentry.js static/js/richtext.js static/js/algorithms.js static/js/seo.js static/js/pages.js static/js/mediapicker.js static/js/dashdesign.js static/js/adminbridge.js static/js/dashhost.js static/js/aiassist.js /build/static/js/
RUN npm run build

# ---------- static: hashed + compressed assets (whitenoise) ----------
FROM builder AS static
COPY . /app
COPY --from=assets /build/static/css/tailwind.css /app/static/css/tailwind.css
RUN DJANGO_SETTINGS_MODULE=config.settings.production \
    DJANGO_SECRET_KEY=build-only-not-a-real-secret-key-0123456789abcdefghij DJANGO_ADMIN_URL=build/ SECRETS_KEYS=build:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA= POSTGRES_DB=x POSTGRES_USER=x POSTGRES_PASSWORD=x \
    python manage.py collectstatic --noinput \
 # only what the server runs: no front-end sources, Docker files, requirements or tests
 && rm -rf /app/assets /app/docker /app/requirements /app/media /app/.claude \
 && find /app/apps -type d -name tests -prune -exec rm -rf {} + \
 # compiled ahead: the container's files are read-only, so Python could never cache them itself
 && python -m compileall -q -j 0 /app

# ---------- runtime: small, immutable, non-root ----------
FROM python-base AS runtime
RUN groupadd --system --gid 1000 app && useradd --system --uid 1000 --gid 1000 --no-create-home app \
 && mkdir -p /app/media && chown app:app /app/media
COPY --chmod=755 docker/production/django/entrypoint.sh /entrypoint.sh
COPY --chmod=755 docker/production/django/start.sh /start.sh
COPY --chmod=755 docker/production/django/migrate.sh /migrate.sh
COPY --from=builder /opt/venv /opt/venv
COPY --from=static --chown=app:app /app /app
USER app
EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]
CMD ["/start.sh"]
