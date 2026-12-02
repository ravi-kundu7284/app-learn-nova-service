# Monthly AWS Cost Estimate (`ap-south-1` Mumbai, INR + 18% GST)

*Assumptions: 1 USD = ₹85, 730 hours/month, India 18% GST on AWS billing, 20 GB outbound internet transfer/month, 1 combined EC2 host running Staging + Production containers initially.*

## 1. Free vs. Chargeable Resources Verification
- **EC2 Free Tier**: New AWS accounts receive 12 months of `t3.micro` (750 hrs/mo), 30 GB EBS, and 750 hrs/mo of 1 attached Public IPv4. However, **`t3.micro` (1 GiB RAM) is NOT recommended** for running PostgreSQL + FastAPI together.
- **Public IPv4**: Billed at **$0.005/hr** (~$3.65/mo) per attached Elastic/Public IPv4 after Free Tier hours.
- **S3, ECR, Data Transfer, EBS**: All chargeable beyond Free Tier thresholds; verify current account credits in the AWS Billing Console.

## 2. Recommended Monthly Cost Breakdown (`t4g.small` ARM64 vs `t3.small` x86_64)

| Resource | Specification | Monthly USD | Monthly INR (excl. GST) |
|---|---|---|---|
| **EC2 Compute (Option A — Economical)** | `t4g.small` (2 vCPU, 2 GiB RAM, Graviton2, $0.0112/hr) | $8.18 | ₹695 |
| *EC2 Compute (Option B — x86_64)* | *`t3.small` (2 vCPU, 2 GiB RAM, $0.0224/hr)* | *$16.35* | *₹1,390* |
| **Elastic / Public IPv4** | 1 attached IPv4 ($0.005/hr, post-Free Tier) | $3.65 | ₹310 |
| **EBS gp3 Root + Data Volume** | 30 GB `gp3` (~$0.08/GB-mo) + 4 weekly snapshots (~5 GB delta) | $2.65 | ₹225 |
| **AWS ECR** | ~2 GB private container image storage ($0.10/GB-mo) | $0.20 | ₹17 |
| **Amazon S3 (Docs + Backups)** | ~5 GB standard storage ($0.025/GB) + API requests | $0.18 | ₹15 |
| **Internet Egress (Data Transfer Out)** | 15–20 GB API JSON egress (~$0.099/GB; first 100 GB AWS free tier may offset if eligible) | $1.50 | ₹128 |
| **CloudWatch Basic + Alarms** | Basic EC2 metrics (free) + 3 alarms | $0.30 | ₹26 |
| **Nginx, Certbot, Docker, Azure DevOps, Vercel Hobby** | Open-source / Free tiers | $0.00 | ₹0 |
| **Subtotal (with `t4g.small`)** | | **$16.66** | **₹1,416** |
| **18% GST (India)** | | **$3.00** | **₹255** |
| **Estimated Total (with `t4g.small`)** | | **$19.66/mo** | **~₹1,671/mo** |
| *Estimated Total (with `t3.small`)* | | *$29.30/mo* | *~₹2,491/mo* |

*Note: External AI API token usage (OpenAI/Gemini) and domain renewal (`learnova.in`) are variable operational costs outside AWS billing.*

## 3. When to Scale Beyond Single EC2
- Upgrade EC2 to `t4g.medium` (4 GiB RAM) or split **PostgreSQL to AWS RDS (`db.t4g.micro`)** when CPU stays >70%, RAM >80%, or zero-downtime DB failovers are required.
