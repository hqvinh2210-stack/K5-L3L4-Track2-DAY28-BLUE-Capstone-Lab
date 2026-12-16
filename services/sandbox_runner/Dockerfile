FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DEFAULT_TIMEOUT=120

WORKDIR /app

COPY services/sandbox_runner/requirements.txt /app/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install pip==26.3.1 \
    && python -m pip install -r /app/requirements.txt

COPY shared /app/shared
COPY services/__init__.py /app/services/__init__.py
COPY services/sandbox_runner /app/services/sandbox_runner

EXPOSE 8000
CMD ["uvicorn", "services.sandbox_runner.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
