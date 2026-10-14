FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY app.py main.py ./
COPY context ./context
COPY ret2platform ./ret2platform
COPY napcat ./napcat
COPY router ./router
COPY storage ./storage
COPY utils ./utils
ENV HOST=0.0.0.0
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "main.py"]
