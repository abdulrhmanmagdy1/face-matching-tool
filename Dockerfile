# Web app image (e.g. for Hugging Face Spaces). Build from the repository root:
#   docker build -t face-matching-web . && docker run -p 7860:7860 face-matching-web
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FMT_MODELS_DIR=/app/models

WORKDIR /app

COPY web/requirements.txt web/requirements.txt
RUN pip install --no-cache-dir -r web/requirements.txt

# Download the models at build time so containers start without network access.
COPY core core
RUN python -c "from core import ensure_models; ensure_models()"

COPY web web

RUN useradd --create-home --uid 1000 app
USER app

EXPOSE 7860
CMD ["uvicorn", "web.server:app", "--host", "0.0.0.0", "--port", "7860"]
