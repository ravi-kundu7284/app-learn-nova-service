# AWS EC2, IAM, S3 & DNS Setup (`ap-south-1` Mumbai)

## 1. EC2 Instance Recommendation & Free Tier Verification
- **Recommended Production/Staging Combined Host (Early-Stage)**: **`t4g.small`** (AWS Graviton2 ARM64: **2 vCPU, 2 GiB RAM**, 30 GB `gp3` EBS, `ap-south-1` On-Demand ≈ **$0.0112/hr** / ~$8.18/mo) **or** **`t3.small`** (x86_64: **2 vCPU, 2 GiB RAM**, `ap-south-1` On-Demand ≈ **$0.0224/hr** / ~$16.35/mo).
- **Why NOT `t3.micro` (1 GiB RAM)**: Although `t3.micro` qualifies for the 12-month AWS Free Tier (750 hrs/month), **1 GiB RAM is undersized** when running PostgreSQL (prod + staging) alongside FastAPI, Alembic, Nginx, and Certbot—and spikes during `pip`/`docker` operations risk Linux OOM kills.
- **Free Tier & Chargeable Resources Check**:
  - New AWS accounts get 12 months of Free Tier (750 hrs/month `t3.micro`, 30 GB EBS, 750 hrs/month of 1 attached Public IPv4). Check your AWS Billing Console for any `t4g.small` promotional trial eligibility.
  - **Public IPv4**: Billed at **$0.005/hr** (~$3.65/mo) per Elastic/Public IPv4 address after Free Tier hours. Allocate **1 Elastic IP** only for the EC2 host.
  - **Shared EC2 Limitations**: Running PostgreSQL and FastAPI on one instance means CPU/RAM/Disk I/O are shared, and EC2 host reboots briefly interrupt DB availability. Move PostgreSQL to **AWS RDS (`db.t4g.micro` / `db.t4g.small`)** once daily active users, IOPS contention, or zero-downtime HA require it (`DATABASE_URL` in `.env.production` is the only change needed).

## 2. EC2 Provisioning (Ubuntu 24.04 LTS, `ap-south-1`)
```bash
# Ubuntu 24.04 host bootstrap
sudo apt-get update && sudo apt-get upgrade -y
sudo apt-get install -y docker.io docker-compose-v2 nginx certbot python3-certbot-nginx awscli ufw unattended-upgrades
sudo usermod -aG docker "$USER"

# Dedicated restricted deployment user (for Azure DevOps SSH)
sudo adduser --disabled-password --gecos "" deploy
sudo usermod -aG docker deploy
sudo mkdir -p /opt/learnova && sudo chown -R deploy:deploy /opt/learnova
```

## 3. Security Group (`learnova-ec2-sg`)
| Type | Protocol | Port | Source | Purpose |
|---|---|---|---|---|
| SSH | TCP | 22 | `<ADMIN_IP>/32` *(never `0.0.0.0/0`)* | Admin & CI/CD SSH |
| HTTP | TCP | 80 | `0.0.0.0/0` | Redirect to HTTPS & ACME HTTP-01 |
| HTTPS | TCP | 443 | `0.0.0.0/0` | Public Nginx TLS API |
| PostgreSQL | TCP | 5432 | **Not opened** | Local Docker network only |
| FastAPI | TCP | 8000 / 8001 | **Not opened** | Bound to `127.0.0.1` only |

## 4. IAM Instance Role (`LearnovaEC2Role`) — No Static Keys on Server
Attach an IAM Role directly to the EC2 instance with least-privilege permissions:
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ECRPullOnly",
      "Effect": "Allow",
      "Action": [
        "ecr:GetAuthorizationToken",
        "ecr:BatchGetImage",
        "ecr:GetDownloadUrlForLayer",
        "ecr:BatchCheckLayerAvailability"
      ],
      "Resource": "*"
    },
    {
      "Sid": "S3PrivateDocsAndBackups",
      "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:GetObject", "s3:HeadObject", "s3:ListBucket"],
      "Resource": [
        "arn:aws:s3:::learnova-prod-private",
        "arn:aws:s3:::learnova-prod-private/*",
        "arn:aws:s3:::learnova-staging-private",
        "arn:aws:s3:::learnova-staging-private/*"
      ]
    },
    {
      "Sid": "CloudWatchBasicAgent",
      "Effect": "Allow",
      "Action": ["cloudwatch:PutMetricData", "logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
      "Resource": "*"
    }
  ]
}
```

## 5. S3 Buckets, Lifecycle & Encryption
Create private buckets `learnova-prod-private` and `learnova-staging-private` in `ap-south-1`:
- **Block Public Access**: Enable all 4 Block Public Access settings.
- **Default Encryption**: SSE-S3 (`AES256`).
- **Versioning**: Enabled on `learnova-prod-private`.
- **Lifecycle Rule**: Expire prefix `backups/` after **30 days**. Keep `prod/documents/` and `staging/documents/` logically isolated from `backups/`.

```powershell
# Windows PowerShell (AWS CLI) — create ECR repo & private S3 bucket
aws ecr create-repository --repository-name learnova-api --region ap-south-1 --image-scanning-configuration scanOnPush=true
aws s3api create-bucket --bucket learnova-prod-private --region ap-south-1 --create-bucket-configuration LocationConstraint=ap-south-1
aws s3api put-public-access-block --bucket learnova-prod-private --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-versioning --bucket learnova-prod-private --versioning-configuration Status=Enabled
```

## 6. DNS & CloudWatch Monitoring
- **DNS A Records**: Point `api.learnova.in` and `staging-api.learnova.in` to the EC2 Elastic IPv4.
- **CloudWatch + Budget Alerts**: Enable EC2 CloudWatch CPU alarm (`> 80%` for 5 mins), install Amazon CloudWatch Agent (or lightweight `cron` disk alert in `scripts/health-check.sh`) for RAM/Disk (`>= 85%`), and configure an **AWS Budget** alert at ₹1,500/month and ₹2,500/month.
