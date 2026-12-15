FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY services/mcp_data/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home app
COPY services/mcp_data /app/services/mcp_data
COPY shared /app/shared
USER 10001
CMD ["uvicorn", "services.mcp_data.tools:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
