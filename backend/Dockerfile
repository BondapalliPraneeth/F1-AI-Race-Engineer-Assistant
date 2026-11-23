FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/backend

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .
# Telemetry parquet paths are stored in the DB relative to the working dir (/srv/backend), so ship the sample data there.
COPY data/sample/ /srv/backend/data/sample/
# Pure-Python engineering packages (telemetry, ml, strategy, ai) live at repo root.
COPY telemetry/ /srv/telemetry/
COPY ml/ /srv/ml/
COPY strategy/ /srv/strategy/
COPY ai/ /srv/ai/
COPY ingestion/ /srv/ingestion/
ENV PYTHONPATH=/srv:/srv/backend

RUN useradd -m app && mkdir -p /srv/data/reports && chown -R app /srv
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8000/api/v1/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
