FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

ARG PIP_INDEX_URL=https://pypi.org/simple
ARG PIP_TRUSTED_HOST=

COPY apps/api/pyproject.toml apps/api/README.md ./
COPY apps/api/src ./src

RUN pip install --upgrade pip &&     if [ -n "$PIP_TRUSTED_HOST" ]; then       pip install ".[local-asr]" -i "$PIP_INDEX_URL" --trusted-host "$PIP_TRUSTED_HOST";     else       pip install ".[local-asr]" -i "$PIP_INDEX_URL";     fi

RUN mkdir -p /app/data/db /app/data/assets /app/data/logs /app/data/models

EXPOSE 8000

CMD ["uvicorn", "retro_app.main:app", "--host", "0.0.0.0", "--port", "8000"]
