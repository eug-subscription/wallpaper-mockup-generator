# API and worker image (same code, different command). Python 3.15, dependencies from uv.lock.
FROM python:3.15-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY engine engine
COPY api api
COPY worker worker
COPY docker-entrypoint.sh /usr/local/bin/

# The entrypoint starts as root only to hand /data to this user, then runs the command as it.
RUN useradd --system --uid 10001 --home-dir /app app && mkdir -p /data && chown app /data
ENTRYPOINT ["docker-entrypoint.sh"]

EXPOSE 8000
# After the migrations, Funky's files are brought under its workspace (api/workspaces.py): the worker waits for the API,
# so no job starts before its saved AI answers are there. The cost estimate runs once (api/costs.py), and approved
# rooms with no alt-text endings are queued to get them (api/alt_tails.py); neither stops the API from starting.
CMD ["sh", "-c", "alembic -c api/alembic.ini upgrade head && python -m api.workspaces files && (python -m api.costs estimate || true) && (python -m api.queue rooms || true) && exec uvicorn api.main:app --host 0.0.0.0 --port 8000"]
