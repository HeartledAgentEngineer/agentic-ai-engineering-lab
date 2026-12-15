# typeFREE — Azure Edition: Diktat-Server (FastAPI + Azure AI Speech F0).
# Build-Kontext ist der Portfolio-Ordner:
#   docker build -f TypeFree/server/Dockerfile -t typefree-azure .
# Start (Schlüssel/Endpunkte per env, niemals im Image):
#   docker run --rm -p 127.0.0.1:8101:8000 --env-file shared_core/.env typefree-azure
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

COPY shared_core/requirements_azure.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY shared_core/ /app/shared_core/
COPY TypeFree/server/ /app/server/

EXPOSE 8000
CMD ["uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", "8000"]
