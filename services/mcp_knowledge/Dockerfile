FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY services/mcp_knowledge/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home app
COPY services/mcp_knowledge /app/services/mcp_knowledge
COPY shared /app/shared
USER 10001
CMD ["uvicorn", "services.mcp_knowledge.tools:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
