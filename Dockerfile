FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY app.py main.py config.py ret2platform.py reporter.py router.py storage.py ./
COPY napcat ./napcat
ENV HOST=0.0.0.0
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "main.py"]
