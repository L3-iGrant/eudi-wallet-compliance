# syntax=docker/dockerfile:1.7

# The CB-AdES validation service. The portal's nginx forwards
# /api/cb-ades/ to it (deploy/nginx/default.conf.template).

FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.4 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --extra pki --extra service --no-install-project
COPY cb_ades ./cb_ades
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --extra pki --extra service

USER 65534
EXPOSE 8000
CMD ["/app/.venv/bin/uvicorn", "cb_ades.service:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
