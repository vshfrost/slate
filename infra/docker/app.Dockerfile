# Образ backend (app/). Контекст збірки — корінь репо.
# Базові образи з Docker Hub; стек E2E бере їх із дзеркала (infra/compose.e2e.yaml).
ARG NODE_IMAGE=node:24.21.0-alpine
ARG PYTHON_IMAGE=python:3.14.8-slim-trixie
FROM ghcr.io/astral-sh/uv:0.12.23 AS uv

# Борда (web/): збирається тут, у образі лишаються лише готові файли — Node у ньому нема.
FROM ${NODE_IMAGE} AS board
WORKDIR /board
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM ${PYTHON_IMAGE} AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
# Спершу лише залежності — шар кешується, доки не змінився uv.lock.
COPY app/pyproject.toml app/uv.lock app/.python-version ./
RUN uv sync --locked --no-default-groups --no-install-project
COPY app/domain domain
COPY app/application application
COPY app/infrastructure infrastructure
COPY app/bootstrap bootstrap
COPY --from=board /board/dist bootstrap/board
RUN uv sync --locked --no-default-groups --no-editable

FROM ${PYTHON_IMAGE}
# ffprobe (пакет ffmpeg) читає заголовки файлу роздачі під час перевірки, ffmpeg ремуксить скачане.
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
RUN useradd --system --uid 10001 --no-create-home slate
# Точки монтування тек .strm і скачувань: іменований том успадковує власника.
RUN mkdir /strm /downloads && chown slate /strm /downloads
COPY --from=build /opt/venv /opt/venv
# Версія збірки для `/version`: `docker build --build-arg SLATE_VERSION=<тег чи sha>`.
ARG SLATE_VERSION=dev
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SLATE_VERSION=$SLATE_VERSION
USER slate
EXPOSE 8000
# Міграції й початкові користувачі — перед стартом: схема відповідає коду образу, а користувачі — оточенню.
CMD ["sh", "-c", "python -m bootstrap.migrate && python -m bootstrap.users && exec uvicorn --factory bootstrap.api:create_app --host 0.0.0.0 --port 8000"]
