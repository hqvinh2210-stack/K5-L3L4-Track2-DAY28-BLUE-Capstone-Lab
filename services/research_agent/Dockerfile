FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DEFAULT_TIMEOUT=120

WORKDIR /app

COPY services/research_agent/requirements.txt /app/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install pip==26.3.1 \
    && python -m pip install -r /app/requirements.txt

COPY shared /app/shared
COPY services/__init__.py /app/services/__init__.py
COPY services/research_agent /app/services/research_agent

RUN useradd --uid 10011 --no-create-home --shell /usr/sbin/nologin app
USER 10011

EXPOSE 8000
CMD ["uvicorn", "services.research_agent.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
