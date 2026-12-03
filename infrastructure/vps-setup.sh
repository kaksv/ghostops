#!/usr/bin/env bash
# One-time VPS setup: Ubuntu 24.04, Docker, Nginx, Certbot, GhostOps.
# Run as root on a fresh VPS with DNS already pointing api.<domain> at it.
set -euo pipefail

DOMAIN="${1:?usage: vps-setup.sh api.example.com}"
VERCEL_URL="${2:?usage: vps-setup.sh api.example.com https://ghostops.vercel.app}"

echo "==> Installing Docker + Nginx + Certbot"
apt-get update -qq
apt-get install -y -qq ca-certificates curl gnupg nginx certbot python3-certbot-nginx git
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update -qq
apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-compose-plugin

echo "==> Firewall: allow SSH, 80, 443 only (everything else stays closed)"
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

echo "==> Deploy directory"
mkdir -p /opt/ghostops

echo "==> Nginx site"
sed -e "s/api.ghostops.example.com/${DOMAIN}/g" /opt/ghostops/infrastructure/nginx/ghostops.conf \
  > /etc/nginx/sites-available/ghostops
# first issue certs with a temporary http-only config
certbot --nginx -d "${DOMAIN}" --non-interactive --agree-tos --register-unsafely-without-email || true

ln -sf /etc/nginx/sites-available/ghostops /etc/nginx/sites-enabled/ghostops
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx

cat <<EOF

Done (after you clone the repo to /opt/ghostops). Next:
  cd /opt/ghostops
  cp .env.example .env  # set POSTGRES_PASSWORD, GHOSTOPS_JWT_SECRET, GHOSTOPS_DEMO_PASSWORD
  # also set GHOSTOPS_CORS_ORIGINS in docker-compose.prod.yml to ${VERCEL_URL}
  docker compose -f docker-compose.prod.yml --env-file .env up -d --build
  docker compose -f docker-compose.prod.yml exec ollama ollama pull llama3.2
EOF
