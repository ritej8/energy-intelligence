FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-api.txt requirements-rag.txt ./
RUN python -m pip install --no-cache-dir \
    -r requirements.txt \
    -r requirements-api.txt \
    -r requirements-rag.txt

COPY backend ./backend
COPY src ./src
COPY config ./config
COPY scripts ./scripts
COPY corpus/sources.csv ./corpus/sources.csv
COPY alembic.ini ./

EXPOSE 8000

CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
