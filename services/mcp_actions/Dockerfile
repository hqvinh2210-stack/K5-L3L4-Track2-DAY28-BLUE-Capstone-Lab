FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && apt-get clean

COPY services/mcp_actions/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY shared /app/shared
COPY services/__init__.py /app/services/__init__.py
COPY services/mcp_actions /app/services/mcp_actions

RUN useradd --uid 10014 --no-create-home --shell /usr/sbin/nologin app
USER 10014

EXPOSE 8000
CMD ["uvicorn", "services.mcp_actions.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
