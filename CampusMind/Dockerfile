FROM python:3.12-slim
WORKDIR /app

# Slim install using ChromaDB's ONNX embeddings (no PyTorch) to fit in Render Free 512 MB RAM.
COPY requirements-render.txt .
RUN pip install --no-cache-dir -r requirements-render.txt

COPY . .
EXPOSE 8000
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
