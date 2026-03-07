#!/usr/bin/env bash
set -euo pipefail
trap 'echo ">>> ERROR: Script failed at line $LINENO. Check output above."; exit 1' ERR

echo "=== Influencer Analytics — VM Setup ==="

# 1. Update system
sudo apt-get update
sudo apt-get upgrade -y || echo "WARNING: Some packages could not be upgraded. Continuing..."

# 2. Install Docker
if ! command -v docker &> /dev/null; then
    curl -fsSL https://get.docker.com | sudo sh
    sudo usermod -aG docker "$USER"
    echo ""
    echo "Docker installed. Log out and back in for group changes, then re-run this script."
    exit 0
fi

# 3. Install Docker Compose plugin (if not present)
if ! docker compose version &> /dev/null; then
    sudo apt-get install -y docker-compose-plugin
fi

# 4. Locate repo directory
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

# 5b. Validate critical settings
# shellcheck disable=SC1091
source .env
if [ -z "${IA_DB_PASSWORD:-}" ]; then
    echo ">>> ERROR: IA_DB_PASSWORD is not set in .env"
    echo ">>>   nano $REPO_DIR/.env"
    exit 1
fi

# 6. Open firewall ports (Oracle Cloud iptables) — idempotent
open_port() {
    local port="$1"
    if ! sudo iptables -C INPUT -m state --state NEW -p tcp --dport "$port" -j ACCEPT 2>/dev/null; then
        local reject_line
        reject_line=$(sudo iptables -L INPUT --line-numbers -n | grep -i -m1 'REJECT\|DROP' | awk '{print $1}') || true
        if [ -n "$reject_line" ]; then
            sudo iptables -I INPUT "$reject_line" -m state --state NEW -p tcp --dport "$port" -j ACCEPT
        else
            sudo iptables -A INPUT -m state --state NEW -p tcp --dport "$port" -j ACCEPT
        fi
    fi
}

open_port 80
open_port 443

# Persist iptables rules across reboots
if ! dpkg -l iptables-persistent &>/dev/null; then
    echo "Installing iptables-persistent..."
    echo iptables-persistent iptables-persistent/autosave_v4 boolean true | sudo debconf-set-selections
    echo iptables-persistent iptables-persistent/autosave_v6 boolean true | sudo debconf-set-selections
    sudo apt-get install -y iptables-persistent
fi
sudo netfilter-persistent save

# 7. Setup swap if not already present (helps during Docker builds)
if [ ! -f /swapfile ]; then
    echo "Setting up 2GB swap..."
    sudo fallocate -l 2G /swapfile
    sudo chmod 600 /swapfile
    sudo mkswap /swapfile
    sudo swapon /swapfile
    echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
fi

# 8. Configure Docker log rotation
if [ ! -f /etc/docker/daemon.json ]; then
    echo '{"log-driver":"json-file","log-opts":{"max-size":"50m","max-file":"5"}}' \
      | sudo tee /etc/docker/daemon.json > /dev/null
    sudo systemctl restart docker
fi

# 9. Build and start
docker compose build
docker compose up -d --wait

# 10. Enable auto-start on reboot (dynamic path substitution)
sed "s|/home/ubuntu/influencer-analytics|$REPO_DIR|g; s|User=ubuntu|User=$USER|g; s|Group=ubuntu|Group=$USER|g" \
  scripts/influencer-analytics.service | sudo tee /etc/systemd/system/influencer-analytics.service > /dev/null
sudo systemctl daemon-reload
sudo systemctl enable influencer-analytics.service

# 11. Get public IP
PUBLIC_IP=$(curl -s --connect-timeout 5 ifconfig.me 2>/dev/null) || PUBLIC_IP="<your-public-ip>"

echo ""
echo "=== Stack is running ==="
echo "Dashboard: http://$PUBLIC_IP"
echo "Logs:      docker compose logs -f"
echo "Status:    docker compose ps"
echo ""
echo ">>> IMPORTANT: Ensure your Oracle Cloud VCN Security List allows"
echo ">>> ingress TCP traffic on ports 80 and 443 from 0.0.0.0/0."
echo ">>> This must be configured in the Oracle Cloud Console:"
echo ">>> Networking -> Virtual Cloud Networks -> <your VCN> -> Security Lists"
