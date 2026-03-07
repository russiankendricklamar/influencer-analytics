# Oracle Cloud Always Free Deployment

## Summary

Migrate the full influencer-analytics pipeline from local laptop to Oracle Cloud Always Free ARM VM with Docker Compose. Zero cost, 24/7 autonomy, browser-accessible dashboard.

## Oracle Cloud Always Free Resources

- **Compute**: Ampere A1 VM — 4 OCPU (ARM64), 24 GB RAM
- **Storage**: 200 GB boot volume
- **Network**: 10 TB/month outbound, public IP
- **Cost**: $0 (Always Free tier, no expiration)

## Architecture

```
Oracle Cloud VM (ARM64, 4 CPU, 24 GB RAM)
+-- Docker Compose
|   +-- postgres:16           -- database (persistent volume)
|   +-- app-collector         -- data collection + analysis + APScheduler
|   +-- app-dashboard         -- Streamlit dashboard (port 8501)
|   +-- caddy                 -- reverse proxy + auto-SSL (Let's Encrypt)
+-- Docker Volumes
    +-- pgdata/               -- PostgreSQL data
    +-- models/               -- trained ML models (joblib)
    +-- media/                -- downloaded media files
```

## Code Changes Required

### New files (infrastructure only)

| File | Purpose |
|------|---------|
| `Dockerfile` | Multi-stage build for ARM64 Python app |
| `docker-compose.yml` | Service orchestration (postgres, app, caddy) |
| `Caddyfile` | Reverse proxy config with auto-SSL |
| `.dockerignore` | Exclude tests, venv, cache |
| `scripts/deploy.sh` | VM setup automation script |

### Existing code changes

- **None required** — S3 fallback to local FS already exists, config reads from .env, all collectors are platform-agnostic
- Scheduler already defined in `scheduler/jobs.py` — just needs to run as a persistent process

## ARM64 Compatibility

| Package | ARM64 Status |
|---------|-------------|
| torch/torchvision | Official ARM wheels on PyPI |
| xgboost | Builds from source, works |
| lightgbm | Builds from source, works |
| curl-cffi | ARM wheel available |
| instagrapi | Pure Python |
| yt-dlp | Pure Python |
| spacy | ARM wheels available |
| transformers | Pure Python (torch handles compute) |

## Networking

- Caddy provides automatic HTTPS via Let's Encrypt
- Streamlit exposed through reverse proxy
- Oracle Cloud security list: open ports 80 (HTTP), 443 (HTTPS), 22 (SSH)
- Optional: use free subdomain (e.g., DuckDNS) or custom domain

## Data Persistence

- PostgreSQL data persists via Docker named volume
- Models saved to mounted volume (no S3 needed)
- Media files on local volume
- All data survives container restarts and VM reboots

## Monitoring

- Docker health checks on all containers
- `docker compose logs -f` for debugging
- Systemd service for auto-restart on VM reboot

## Decision Log

| Decision | Rationale |
|----------|-----------|
| Docker Compose over bare metal | Reproducible, easy to update, isolation |
| Caddy over nginx | Automatic SSL, simpler config |
| Single VM over multiple | Simpler, all resources on one machine |
| Local FS over S3 | Free, code already supports it |
| ARM64 | Only option in Always Free tier, sufficient for workload |
