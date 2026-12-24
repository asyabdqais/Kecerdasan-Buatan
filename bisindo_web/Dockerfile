# Multi-stage Dockerfile untuk Isyarat · BISINDO Vision AI
# Dapat digunakan di Render (Docker), Hugging Face Spaces, Railway, Koyeb, maupun VPS.

# Stage 1: Build Svelte 5 + Vite 6 frontend ke static/
FROM node:20-alpine AS frontend-builder
WORKDIR /build/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python 3.11 FastAPI + Scikit-Learn Runtime
FROM python:3.11-slim AS runtime
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY ai_engine.py features.py server.py landmarks.csv ./
COPY --from=frontend-builder /build/static ./static

# Pre-warm cache evaluasi CV berbasis SHA-256 agar cold-start container hanya ~2 detik
RUN python -c "from ai_engine import BisindoAIEngine; BisindoAIEngine()"

EXPOSE 8000

CMD ["sh", "-c", "uvicorn server:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
