# Deployment Guide — Oracle Cloud Always Free

## Prerequisites

- Oracle Cloud account (free, credit card required but never charged for Always Free)
- SSH client on your local machine

## 1. Create Oracle Cloud VM

1. Go to cloud.oracle.com -> Compute -> Instances -> Create Instance
2. **Shape**: VM.Standard.A1.Flex (Ampere ARM)
3. **OCPU**: 4, **RAM**: 24 GB (max for Always Free)
4. **Image**: Ubuntu 22.04 Minimal (aarch64)
5. **Boot volume**: 200 GB (max for Always Free)
6. **SSH key**: upload your public key
7. Note the **public IP** after creation

## 2. Configure Security List

Go to Networking -> Virtual Cloud Networks -> your VCN -> Security Lists -> Default:

Add **Ingress Rules**:

| Source CIDR | Protocol | Dest Port | Description |
|-------------|----------|-----------|-------------|
| 0.0.0.0/0 | TCP | 80 | HTTP |
| 0.0.0.0/0 | TCP | 443 | HTTPS |
| 0.0.0.0/0 | TCP | 22 | SSH (already exists) |

## 3. SSH into VM

```bash
ssh ubuntu@<public-ip>
```

## 4. Clone Repository

```bash
git clone https://github.com/YOUR_USER/influencer-analytics.git ~/influencer-analytics
```

## 5. Run Deploy Script

```bash
cd ~/influencer-analytics
bash scripts/deploy.sh
```

First run installs Docker. **Log out and back in**, then run again:

```bash
bash scripts/deploy.sh
```

Second run prompts you to edit `.env`. Set at minimum:

```bash
nano .env
# Set: IA_DB_PASSWORD=your-secure-password
# Set: IA_IG_USERNAME, IA_IG_PASSWORD (if using Instagram)
# Set: IA_YOUTUBE_API_KEY (if using YouTube)
```

Run a third time to start the stack:

```bash
bash scripts/deploy.sh
```

## 6. Verify

```bash
# Check all services are running
docker compose ps

# Check dashboard
curl -s http://localhost | head -5

# View collector logs
docker compose logs collector --tail 20

# View all logs
docker compose logs -f
```

Dashboard is accessible at `http://<public-ip>`.

## 7. Optional: Custom Domain with SSL

1. Get a free subdomain at [DuckDNS](https://www.duckdns.org/)
2. Point it to your VM's public IP
3. Edit `Caddyfile`:

```
your-name.duckdns.org {
    reverse_proxy dashboard:8501
}
```

4. Restart Caddy:

```bash
docker compose restart caddy
```

Caddy auto-provisions a Let's Encrypt SSL certificate.

## Maintenance

```bash
# Update to latest code
cd ~/influencer-analytics
git pull
docker compose build
docker compose up -d

# View resource usage
docker stats

# Restart a single service
docker compose restart collector

# Database backup
docker compose exec postgres pg_dump -U postgres influencer_analytics > backup.sql

# Restore from backup
cat backup.sql | docker compose exec -T postgres psql -U postgres influencer_analytics
```

## Resource Usage (estimated)

| Service | CPU | RAM |
|---------|-----|-----|
| PostgreSQL | ~0.1 OCPU | ~500 MB |
| Collector (idle) | ~0.05 OCPU | ~200 MB |
| Collector (running) | ~1 OCPU | ~2 GB |
| Dashboard | ~0.2 OCPU | ~500 MB |
| Caddy | ~0.01 OCPU | ~20 MB |
| **Total (idle)** | **~0.4 OCPU** | **~1.2 GB** |
| **Total (peak)** | **~1.5 OCPU** | **~3.2 GB** |

Plenty of headroom on a 4 OCPU / 24 GB VM.
