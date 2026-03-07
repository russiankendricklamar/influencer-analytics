# ── Builder stage ──
FROM python:3.12-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    git \
    cmake \
    libffi-dev \
    libcurl4-openssl-dev \
    libssl-dev \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir poetry==1.8.5

WORKDIR /app
COPY pyproject.toml poetry.lock ./

# Export requirements (without dev deps) and install into venv
RUN poetry export --without dev --without-hashes -f requirements.txt -o requirements.txt

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Install CPU-only torch first (much smaller on ARM64, ~200MB vs ~2.5GB)
RUN pip install --no-cache-dir \
    torch torchvision --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir -r requirements.txt

# ── Runtime stage ──
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    ffmpeg \
    curl \
    libcurl4 \
    libffi8 \
    && rm -rf /var/lib/apt/lists/*

# Copy virtualenv from builder (preserves correct shebangs and paths)
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Download NLP models before source code (better layer caching)
RUN python -c "\
import nltk; \
nltk.download('vader_lexicon', download_dir='/usr/local/nltk_data'); \
nltk.data.find('sentiment/vader_lexicon.zip')"

RUN python -m spacy download en_core_web_sm \
    && python -c "import spacy; spacy.load('en_core_web_sm')"

# Verify yt-dlp is available
RUN yt-dlp --version

# Create non-root user
RUN groupadd --gid 1000 appuser \
    && useradd --uid 1000 --gid appuser --shell /bin/bash --create-home appuser

WORKDIR /app

# Copy source code (ordered by change frequency: least → most)
COPY alembic/ alembic/
COPY alembic.ini .
COPY pyproject.toml .
COPY src/ src/

# Create dirs for volumes
RUN mkdir -p /app/data/media /app/models \
    && chown -R appuser:appuser /app /usr/local/nltk_data

ENV PYTHONPATH=/app/src
ENV PYTHONUNBUFFERED=1
ENV NLTK_DATA=/usr/local/nltk_data

USER appuser

ENTRYPOINT ["python", "-m", "influencer_analytics.main"]
