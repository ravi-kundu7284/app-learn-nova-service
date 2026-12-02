# Docker & Nginx Deployment Guide

## 1. Local Development (Docker Compose)
### Windows PowerShell
```powershell
Copy-Item .env.development.example .env.development
docker compose up -d --build
docker compose exec api alembic upgrade head
Invoke-WebRequest http://127.0.0.1:8000/api/v1/health/ready
```

### Ubuntu / Linux
```bash
cp .env.development.example .env.development
docker compose up -d --build
docker compose exec api alembic upgrade head
curl -fsS http://127.0.0.1:8000/api/v1/health/ready
```

## 2. Staging & Production Deployment on EC2
1. Clone repository on EC2 into `/opt/learnova/app-learn-nova-service`.
2. Create `.env.staging` from `.env.staging.example` and `.env.production` from `.env.production.example` (chmod `600`).
3. Deploy using immutable image tag:
```bash
chmod +x scripts/*.sh
./scripts/deploy.sh staging 123456789012.dkr.ecr.ap-south-1.amazonaws.com/learnova-api:<commit-sha>
./scripts/deploy.sh production 123456789012.dkr.ecr.ap-south-1.amazonaws.com/learnova-api:<commit-sha>
```

## 3. Nginx Reverse Proxy & Let's Encrypt TLS Setup (Ubuntu)
```bash
sudo mkdir -p /var/www/certbot
sudo cp nginx/api.conf /etc/nginx/sites-available/api.learnova.in
sudo cp nginx/staging-api.conf /etc/nginx/sites-available/staging-api.learnova.in
sudo ln -sf /etc/nginx/sites-available/api.learnova.in /etc/nginx/sites-enabled/
sudo ln -sf /etc/nginx/sites-available/staging-api.learnova.in /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default

# Obtain initial TLS certificates (once DNS A records point to EC2)
sudo certbot --nginx -d api.learnova.in -d staging-api.learnova.in --non-interactive --agree-tos -m ops@learnova.in

# Test Nginx config and reload
sudo nginx -t && sudo systemctl reload nginx

# Verify Certbot auto-renewal timer
sudo certbot renew --dry-run
```
