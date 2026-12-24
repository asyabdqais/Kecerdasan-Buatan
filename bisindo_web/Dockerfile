# Production Dockerfile untuk Isyarat · BISINDO Vision AI
# Siap untuk Hugging Face Spaces (100% gratis tanpa kartu kredit, port 7860, non-root UID 1000)
# serta kompatibel dengan Railway, Koyeb, Render, dan VPS (otomatis mengikuti $PORT).

FROM python:3.11-slim
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860

COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY ai_engine.py features.py server.py landmarks.csv ./
COPY static ./static

# Pre-warm cache evaluasi CV berbasis SHA-256 & buka izin baca/tulis untuk user non-root HF Spaces (UID 1000)
RUN python -c "from ai_engine import BisindoAIEngine; BisindoAIEngine()" && \
    chmod -R a+rwX /app

EXPOSE 7860

CMD ["sh", "-c", "uvicorn server:app --host 0.0.0.0 --port ${PORT:-7860} --workers 1"]
