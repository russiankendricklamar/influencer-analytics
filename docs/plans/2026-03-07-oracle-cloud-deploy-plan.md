# Oracle Cloud Always Free Deployment — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Containerize the influencer-analytics pipeline with Docker Compose and deploy to Oracle Cloud Always Free ARM64 VM for 24/7 autonomous operation.

**Architecture:** Four Docker services (postgres, app-collector with APScheduler, app-dashboard with Streamlit, caddy for reverse proxy with auto-SSL) sharing a Docker network. PostgreSQL data, ML models, and media persist via Docker named volumes. No code changes to existing Python modules — only infrastructure files added.

**Tech Stack:** Docker, Docker Compose, Caddy, PostgreSQL 16, Python 3.12 (ARM64), Oracle Cloud Ampere A1

---

### Task 1: Create .dockerignore

**Files:**
- Create: `.dockerignore`

**Step 1: Write the .dockerignore file**

```
.venv/
venv/
__pycache__/
*.py[cod]
*.egg-info/
dist/
build/
.git/
.gitignore
.idea/
.vscode/
.mypy_cache/
.ruff_cache/
.pytest_cache/
htmlcov/
.coverage
.env
.ig_session.json
data/media/
models/
tests/
docs/
*.md
.DS_Store
Thumbs.db
```

**Step 2: Commit**

```bash
git add .dockerignore
git commit -m "chore: add .dockerignore for Docker build"
```

---

### Task 2: Create Dockerfile (multi-stage, ARM64-compatible)

**Files:**
- Create: `Dockerfile`

**Step 1: Write the Dockerfile**

Key decisions:
- Use `python:3.12-slim` as base (has ARM64 variant)
- Multi-stage build: builder stage installs Poetry + deps, runtime stage copies only what's needed
- Install system deps for psycopg2, curl-cffi, and yt-dlp (ffmpeg)
- Download spaCy model at build time
- Download NLTK data at build time
- Single image serves both `collector` and `dashboard` roles via entrypoint args

```dockerfile
# ── Builder stage ──
FROM python:3.12-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir poetry==1.8.5

WORKDIR /app
COPY pyproject.toml poetry.lock* ./

# Export requirements (without dev deps) and install
RUN poetry export --without dev --without-hashes -f requirements.txt -o requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# Download NLP models at build time
RUN python -m spacy download en_core_web_sm --prefix=/install \
    || /install/bin/python -m spacy download en_core_web_sm 2>/dev/null \
    || true

# ── Runtime stage ──
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy installed Python packages from builder
COPY --from=builder /install /usr/local

WORKDIR /app
COPY src/ src/
COPY alembic/ alembic/
COPY alembic.ini .
COPY pyproject.toml .

# Download NLTK data
RUN python -c "import nltk; nltk.download('vader_lexicon', download_dir='/usr/local/nltk_data')"

# Download spaCy model (if not copied from builder)
RUN python -m spacy download en_core_web_sm || true

# Create dirs for volumes
RUN mkdir -p /app/data/media /app/models

ENV PYTHONPATH=/app/src
ENV PYTHONUNBUFFERED=1
ENV NLTK_DATA=/usr/local/nltk_data

# Default: run CLI. Override CMD in docker-compose per service.
ENTRYPOINT ["python", "-m", "influencer_analytics.main"]
```

**Step 2: Build locally to verify it compiles**

```bash
docker build -t influencer-analytics:test .
```

Expected: image builds successfully (may take 5-10 min on first build).

**Step 3: Commit**

```bash
git add Dockerfile
git commit -m "feat: add multi-stage Dockerfile for ARM64 deployment"
```

---

### Task 3: Create docker-compose.yml

**Files:**
- Create: `docker-compose.yml`

**Step 1: Write docker-compose.yml**

Four services:
1. `postgres` — PostgreSQL 16 with persistent volume
2. `collector` — runs `ia scheduler` (APScheduler daemon)
3. `dashboard` — runs Streamlit on port 8501
4. `caddy` — reverse proxy with auto-SSL

```yaml
services:
  postgres:
    image: postgres:16-alpine
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${IA_DB_NAME:-influencer_analytics}
      POSTGRES_USER: ${IA_DB_USER:-postgres}
      POSTGRES_PASSWORD: ${IA_DB_PASSWORD:?Set IA_DB_PASSWORD in .env}
    volumes:
      - pgdata:/var/lib/postgresql/data
    ports:
      - "127.0.0.1:5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${IA_DB_USER:-postgres}"]
      interval: 10s
      timeout: 5s
      retries: 5

  migrate:
    build: .
    depends_on:
      postgres:
        condition: service_healthy
    env_file: .env
    environment:
      IA_DB_HOST: postgres
    entrypoint: ["python", "-m", "alembic", "upgrade", "head"]
    restart: "no"

  collector:
    build: .
    restart: unless-stopped
    depends_on:
      postgres:
        condition: service_healthy
      migrate:
        condition: service_completed_successfully
    env_file: .env
    environment:
      IA_DB_HOST: postgres
    volumes:
      - models:/app/models
      - media:/app/data/media
    command: ["scheduler"]

  dashboard:
    build: .
    restart: unless-stopped
    depends_on:
      postgres:
        condition: service_healthy
      migrate:
        condition: service_completed_successfully
    env_file: .env
    environment:
      IA_DB_HOST: postgres
    volumes:
      - models:/app/models
    entrypoint: ["python", "-m", "streamlit", "run", "src/influencer_analytics/dashboard/app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
    ports:
      - "127.0.0.1:8501:8501"

  caddy:
    image: caddy:2-alpine
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile
      - caddy_data:/data
      - caddy_config:/config
    depends_on:
      - dashboard

volumes:
  pgdata:
  models:
  media:
  caddy_data:
  caddy_config:
```

**Step 2: Commit**

```bash
git add docker-compose.yml
git commit -m "feat: add docker-compose with postgres, collector, dashboard, caddy"
```

---

### Task 4: Create Caddyfile

**Files:**
- Create: `Caddyfile`

**Step 1: Write Caddyfile**

Two modes: with domain (auto-SSL) and without (local/IP access).
Start with IP-only mode; user can switch to domain later.

```
# ── Option A: IP-only (no SSL) — use this initially ──
:80 {
    reverse_proxy dashboard:8501
}

# ── Option B: Domain with auto-SSL (uncomment when you have a domain) ──
# your-domain.duckdns.org {
#     reverse_proxy dashboard:8501
# }
```

**Step 2: Commit**

```bash
git add Caddyfile
git commit -m "feat: add Caddyfile for reverse proxy"
```

---

### Task 5: Create production .env template

**Files:**
- Modify: `.env.example` — add Docker-specific comments

**Step 1: Update .env.example with production notes**

Append Docker-specific section to existing `.env.example`:

```
# ────────────────────────────────────────────
# Docker Compose / Production Settings
# ────────────────────────────────────────────
# When running via docker-compose, IA_DB_HOST is overridden to "postgres"
# (the Docker service name). Set IA_DB_PASSWORD — it is required.
#
# IA_DB_PASSWORD=your-secure-password-here
#
# Own accounts (for gap analysis in dashboard)
# IA_OWN_TIKTOK_USERNAME=
# IA_OWN_IG_USERNAME=
#
# Instagram 2FA seed (base32 TOTP secret)
# IA_IG_TOTP_SEED=
```

**Step 2: Commit**

```bash
git add .env.example
git commit -m "docs: add Docker production notes to .env.example"
```

---

### Task 6: Create VM setup script

**Files:**
- Create: `scripts/deploy.sh`

**Step 1: Write the deploy script**

This script is run once on a fresh Oracle Cloud Ubuntu VM. It installs Docker, clones the repo, and starts the stack.

```bash
#!/usr/bin/env bash
set -euo pipefail

echo "=== Influencer Analytics — VM Setup ==="

# 1. Update system
sudo apt-get update && sudo apt-get upgrade -y

# 2. Install Docker
if ! command -v docker &> /dev/null; then
    curl -fsSL https://get.docker.com | sudo sh
    sudo usermod -aG docker "$USER"
    echo "Docker installed. Log out and back in for group changes, then re-run this script."
    exit 0
fi

# 3. Install Docker Compose plugin (if not present)
if ! docker compose version &> /dev/null; then
    sudo apt-get install -y docker-compose-plugin
fi

# 4. Clone repo (if not already cloned)
REPO_DIR="$HOME/influencer-analytics"
if [ ! -d "$REPO_DIR" ]; then
    echo "Clone your repo to $REPO_DIR first, then re-run."
    echo "Example: git clone https://github.com/YOUR_USER/influencer-analytics.git $REPO_DIR"
    exit 1
fi

cd "$REPO_DIR"

# 5. Create .env if missing
if [ ! -f .env ]; then
    cp .env.example .env
    echo ""
    echo ">>> Created .env from .env.example."
    echo ">>> Edit .env to set IA_DB_PASSWORD and other secrets:"
    echo ">>>   nano $REPO_DIR/.env"
    echo ""
    exit 0
fi

# 6. Open firewall ports (Oracle Cloud iptables)
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
sudo netfilter-persistent save 2>/dev/null || true

# 7. Build and start
docker compose build
docker compose up -d

echo ""
echo "=== Stack is running ==="
echo "Dashboard: http://$(curl -s ifconfig.me)"
echo "Logs:      docker compose logs -f"
echo "Status:    docker compose ps"
```

**Step 2: Make executable**

```bash
chmod +x scripts/deploy.sh
```

**Step 3: Commit**

```bash
git add scripts/deploy.sh
git commit -m "feat: add VM setup and deploy script for Oracle Cloud"
```

---

### Task 7: Create systemd service for auto-start on reboot

**Files:**
- Create: `scripts/influencer-analytics.service`

**Step 1: Write the systemd unit file**

```ini
[Unit]
Description=Influencer Analytics Docker Compose
Requires=docker.service
After=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/home/ubuntu/influencer-analytics
ExecStart=/usr/bin/docker compose up -d
ExecStop=/usr/bin/docker compose down
TimeoutStartSec=0

[Install]
WantedBy=multi-user.target
```

**Step 2: Add install instructions to deploy script**

After the `docker compose up -d` line in `scripts/deploy.sh`, add:

```bash
# 8. Enable auto-start on reboot
sudo cp scripts/influencer-analytics.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable influencer-analytics.service
```

**Step 3: Commit**

```bash
git add scripts/influencer-analytics.service scripts/deploy.sh
git commit -m "feat: add systemd service for auto-restart on VM reboot"
```

---

### Task 8: Test full stack locally with Docker Compose

**Step 1: Create a test .env file**

```bash
cp .env.example .env
# Edit .env: set IA_DB_PASSWORD=testpass123
```

**Step 2: Build and start the stack**

```bash
docker compose up --build -d
```

Expected: all 5 services start (postgres, migrate, collector, dashboard, caddy).

**Step 3: Verify services are healthy**

```bash
docker compose ps
```

Expected: postgres, collector, dashboard, caddy — all `running`. migrate — `exited (0)`.

**Step 4: Check dashboard is accessible**

```bash
curl -s http://localhost | head -20
```

Expected: HTML response from Streamlit.

**Step 5: Check collector logs**

```bash
docker compose logs collector --tail 20
```

Expected: `scheduler_started` log message with 4 jobs.

**Step 6: Check database has tables**

```bash
docker compose exec postgres psql -U postgres -d influencer_analytics -c "\dt"
```

Expected: tables listed (accounts, posts, post_analyses, etc.).

**Step 7: Tear down after testing**

```bash
docker compose down -v  # -v removes volumes (test data only!)
```

---

### Task 9: Write Oracle Cloud setup guide

**Files:**
- Create: `docs/DEPLOY.md`

**Step 1: Write deployment documentation**

Content outline (brief, actionable steps):

1. **Create Oracle Cloud account** — cloud.oracle.com (free, credit card required but never charged for Always Free)
2. **Create Ampere A1 VM** — shape VM.Standard.A1.Flex, 4 OCPU, 24 GB RAM, Ubuntu 22.04 Minimal (aarch64)
3. **Configure Security List** — add ingress rules for ports 80, 443, 22
4. **SSH into VM** — `ssh ubuntu@<public-ip>`
5. **Clone repo** — `git clone ... ~/influencer-analytics`
6. **Run deploy script** — `bash scripts/deploy.sh` (run twice: first installs Docker, second starts stack)
7. **Edit .env** — set `IA_DB_PASSWORD`, Instagram creds, etc.
8. **Start stack** — `docker compose up -d`
9. **Optional: set up domain** — DuckDNS free subdomain, update Caddyfile
10. **Monitoring** — `docker compose logs -f`, `docker compose ps`

**Step 2: Commit**

```bash
git add docs/DEPLOY.md
git commit -m "docs: add Oracle Cloud deployment guide"
```

---

### Task 10: Generate poetry.lock if missing (needed for Dockerfile)

**Step 1: Check if poetry.lock exists**

```bash
ls -la poetry.lock
```

If missing, generate it:

```bash
poetry lock --no-update
```

**Step 2: Ensure poetry.lock is NOT in .gitignore**

Check `.gitignore` — `poetry.lock` should be committed (it ensures reproducible builds).

**Step 3: Commit if generated**

```bash
git add poetry.lock
git commit -m "chore: add poetry.lock for reproducible Docker builds"
```

---

## Summary of files created

| File | Purpose |
|------|---------|
| `.dockerignore` | Exclude unnecessary files from Docker context |
| `Dockerfile` | Multi-stage ARM64 build for the Python app |
| `docker-compose.yml` | Orchestrate postgres, collector, dashboard, caddy |
| `Caddyfile` | Reverse proxy config (IP-only, domain-ready) |
| `scripts/deploy.sh` | One-command VM setup script |
| `scripts/influencer-analytics.service` | Systemd unit for auto-start |
| `docs/DEPLOY.md` | Step-by-step Oracle Cloud setup guide |

## Existing code changes

| File | Change |
|------|--------|
| `.env.example` | Append Docker/production notes section |

## No changes to

All existing Python source code (`src/`), tests, alembic migrations — everything stays as-is.
