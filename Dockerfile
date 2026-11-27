# API container: FastAPI /ask with the local retrieval models (CPU) and Claude Haiku.
FROM python:3.12-slim

WORKDIR /app

# CPU-only torch: the CUDA build would add several GB that are never used
RUN pip install --no-cache-dir torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt

# Only what the service needs: the code and the processed chunks
COPY src/ src/
COPY api/ api/
COPY data/processed/chunks_with_validity.jsonl data/processed/

# Models are downloaded on the first start into this folder (a named volume in docker-compose.yml)
ENV HF_HOME=/models

EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
