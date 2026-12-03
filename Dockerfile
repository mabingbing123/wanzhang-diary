# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    GPT_HOST=0.0.0.0 \
    GPT_PORT=8000 \
    GPT_DB_PATH=/app/data/tracker.db

WORKDIR /app

# 先装依赖（单独一层，改代码时不必重装依赖）
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install .

# 数据库目录挂载点
RUN mkdir -p /app/data
VOLUME ["/app/data"]

EXPOSE 8000

# 容器内探活（不依赖 curl，用标准库即可）
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health')"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
