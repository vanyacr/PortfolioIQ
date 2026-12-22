FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY apps/api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 appuser
COPY apps/__init__.py ./apps/
COPY apps/api/__init__.py ./apps/api/
COPY apps/api/app ./apps/api/app/
COPY src/__init__.py src/validation.py ./src/
COPY src/ingestion/__init__.py src/ingestion/adapters.py ./src/ingestion/
COPY data/samples ./data/samples/
USER appuser
EXPOSE 8000
CMD ["sh", "-c", "exec python -m uvicorn apps.api.app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
