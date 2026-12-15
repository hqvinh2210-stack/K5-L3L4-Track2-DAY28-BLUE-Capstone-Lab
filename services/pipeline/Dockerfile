FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY services/pipeline/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home app
COPY services/pipeline /app/services/pipeline
COPY shared /app/shared
COPY data_contracts /app/data_contracts
COPY seed/policies /app/seed/policies
USER 10001
CMD ["uvicorn", "services.pipeline.api:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]
