FROM python:3.11-slim

# Security: run as non-root
RUN groupadd -r mechmind && useradd -r -g mechmind mechmind

WORKDIR /app

# Install dependencies first (layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY main.py .
COPY static/ ./static/

# Docs folder for uploaded files (writable by app user)
RUN mkdir -p docs && chown mechmind:mechmind docs

USER mechmind

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')"

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "2", "--log-level", "info"]
