FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv && uv sync --frozen --no-dev || uv sync --no-dev
COPY ghost_agent ./ghost_agent
CMD ["uv", "run", "--no-sync", "python", "-m", "ghost_agent.agent"]
