# Security Hardening Guide

## 1. Host Firewall (UFW) & SSH Hardening (Ubuntu)
```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow from <ADMIN_OR_CI_IP> to any port 22 proto tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable

# Disable password & root SSH logins in /etc/ssh/sshd_config
# PermitRootLogin no
# PasswordAuthentication no
sudo systemctl restart ssh

# Enable automatic security updates
sudo dpkg-reconfigure -plow unattended-upgrades
```

## 2. Container & Network Controls
- Containers run as non-root `appuser` (`uid 1001`) with `read_only: true`, `tmpfs` `/tmp`, and `no-new-privileges:true`.
- PostgreSQL ports are **never** exposed outside Docker networks (`db-staging`, `db-prod`).
- FastAPI binds strictly to `127.0.0.1:8000` (prod) and `127.0.0.1:8001` (staging); Nginx handles TLS 1.2/1.3, security headers, 2 MB body cap, and per-IP rate limiting.
- Log rotation is enforced via Docker `json-file` (`max-size`, `max-file`).
- Never log passwords, JWT tokens, `AI_API_KEY`, or private learner data.

## 3. Secrets & Scanning
- Store production secrets in **AWS SSM Parameter Store (`SecureString`)** (free for standard parameters) and render `.env.production` with `chmod 600`.
- Rotate `JWT_SECRET_KEY`, `POSTGRES_PASSWORD`, and CI IAM keys every 90 days.
- CI enforces `ruff`, `pip-audit`, and `trivy image --severity HIGH,CRITICAL`.
