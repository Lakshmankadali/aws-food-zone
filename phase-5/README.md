# Phase 5: Database, Secrets and My Own Orders API

Part of **[Food Zone on AWS](../README.md)**.

**Goal:** give Food Zone a real place to store orders that survives any server being replaced, keep the database password out of code and images, and write a small API of my own that the load balancer serves next to the website.

**Status:** ✅ Completed 5 to 10 Dec 2026 in three sessions · **Region:** eu-north-1 (Stockholm) · **Cost:** RDS, NAT gateway, ALB and EC2 only while working; database deleted at the end with a final snapshot

---

## Architecture

```mermaid
flowchart LR
    User((User)) -->|"/"| ALB
    User -->|"/api/*"| ALB
    subgraph VPC["VPC 10.0.0.0/16"]
      ALB["Application Load Balancer<br/>default → website TG :80<br/>rule 10: /api/* → API TG :8000"]
      subgraph ASG["Auto Scaling group (launch template v2), private subnets 1a + 1b"]
        EC2["Each EC2 instance<br/>Nginx website container :80<br/>Flask API container :8000"]
      end
      RDS[("RDS PostgreSQL<br/>private, encrypted<br/>port 5432 from app SG only")]
    end
    SM[Secrets Manager<br/>RDS-managed password]
    ALB --> EC2
    EC2 -->|"TLS (sslmode=require)"| RDS
    EC2 -->|instance role| SM
```

Security groups form a chain: **internet → ALB SG (80) → app SG (80 and 8000 from the ALB SG only) → DB SG (5432 from the app SG only)**.

---

## What I built

### Database (RDS PostgreSQL)

| Setting | Value | Why |
|---|---|---|
| Engine and size | PostgreSQL, `db.t4g.micro`, 20 GB gp3 | Smallest practical setup |
| Network | DB subnet group of the two private subnets, not publicly accessible | From my laptop the endpoint resolved to `10.0.12.167` and port 5432 was unreachable, as intended |
| Password | `--manage-master-user-password`: RDS generates it and stores it in Secrets Manager | Nobody, including me, typed or saw the password |
| Encryption | At rest with KMS (`--storage-encrypted`); in transit with TLS (`sslmode=require`, `pg_stat_ssl` showed `t`) | |
| Backups | Automated backups (1 day retention), manual snapshot | Needed for point-in-time restore |
| Access | Instance role has an inline policy allowing `secretsmanager:GetSecretValue` on **that one secret only** | Least privilege |

### Orders API (my own code, [`api/`](./api))

A small Flask app run by Gunicorn in a non-root Python container (`lakshmankadali/foodzone-api:1.0`, 69 MB compressed).

| Endpoint | Behaviour |
|---|---|
| `GET /api/health` | Connects to the database and runs `SELECT 1` |
| `GET /api/orders` | Latest 50 orders as JSON |
| `POST /api/orders` | Validates input (400 if `customer_name` or `item` is missing, or `quantity` is not a positive whole number) and inserts with **parameterised queries**; returns 201 |

- Settings come from environment variables (`DB_HOST`, `DB_SECRET_ARN`); the password is read from Secrets Manager with boto3 and the instance role **for each new connection**, so rotation needs no restart.
- Testing the image on my laptop returned `Unable to locate credentials`, which showed the app runs and no AWS keys are inside the image.

### Running it behind the load balancer

| Piece | Configuration |
|---|---|
| Target group `foodzone-api-tg` | HTTP 8000, health check `/api/health` |
| ALB listener | Default action → website target group; rule priority 10, path `/api/*` → API target group |
| Launch template **version 2** | Created from version 1 (same AMI, type, role, SG) plus Base64 user data that starts the API container, and IMDSv2 hop limit **2** so the container can reach the instance role credentials |
| Auto Scaling group | Version 2, both target groups, ELB health checks, 180 s grace period |

---

## Tests

| Test | Result |
|---|---|
| Laptop → ALB → API → RDS | `GET /api/orders` and `POST /api/orders` from PowerShell over the internet; order 6 saved |
| Validation | Missing name and `"quantity": "two"` both returned **400** |
| SQL injection attempt | `customer_name = "Hacker'); DELETE FROM orders; --"` was stored as plain text; no rows were lost |
| **Accidental `DELETE` without `WHERE`** | Point-in-time restore to a new instance at a time before the delete; the deleted orders were back |
| **Both instances terminated** | The Auto Scaling group launched two new instances, user data started the API, and **all orders were still there** |
| **Password rotation** | `rotate-secret` while serving traffic: new `AWSCURRENT` version, health stayed OK and a new order (id 7) was saved with no restart |

---

## Problems I hit and how I solved them

| Problem | Cause | Fix | Lesson |
|---|---|---|---|
| Point-in-time restore refused: "cannot restore to a time later than 23:15" | Transaction logs reach the backup about every 5 minutes, so the latest restorable time lags behind | Picked a time after the inserts and before the delete (23:14) | Choose the last known good time, and check `LatestRestorableTime` first |
| Container: `Unable to locate credentials` (design check before deploying) | IMDSv2 hop limit 1 does not reach a Docker bridge network | Hop limit 2 on the instance, then in launch template v2 | Containers on EC2 need hop limit 2 |
| `POST /api/orders` through the ALB returned `405 Not Allowed` from **nginx** | The `/api/*` listener rule was not in place yet, so the request went to the website | Verified each link (listener, rules, target health) and created the rule; the `Server` header then showed `gunicorn` | Response headers show which backend answered |
| Docker build: `open Dockerfile: no such file` | Notepad saved `Dockerfile.txt` | Renamed it | Check file names after creating them |
| `docker run` tried to pull an image called `sudo` | A multi-line command lost its last line when pasted into Session Manager | One-line commands with shell variables | Avoid multi-line pastes in Session Manager |

**Design trade-off I would change in production:** `/api/health` checks the database. With ELB health checks on the Auto Scaling group, a database outage would make every instance unhealthy and the group would keep replacing them. A production setup would use a shallow load balancer health check and monitor the database separately.

---

## Clean-up

Deleted the Auto Scaling group (and its instances), the ALB, the NAT gateway and Elastic IP, and the database **with a final snapshot** (`foodzone-db-final`) so the data can be restored for later phases. Kept the target groups, both launch template versions, security groups and the DB subnet group (no hourly cost).

**Not done:** moving food images to S3. The images are part of the React build, so this needs frontend changes; deferred.

## What I learned

- RDS vs a self-managed database, DB subnet groups, automated backups, snapshots, point-in-time restore; Multi-AZ (availability) vs read replicas (performance).
- Secrets Manager with RDS-managed passwords, least-privilege access to one secret, and rotation without downtime.
- Writing and containerising an API: endpoints, HTTP methods and status codes, validation, parameterised SQL, environment-based configuration, non-root images.
- ALB path-based routing, launch template versions, and proving that servers are stateless by replacing all of them.

## Services and tools used

Amazon RDS for PostgreSQL · AWS Secrets Manager · AWS KMS · Elastic Load Balancing (ALB listener rules) · EC2 Auto Scaling · Launch templates · Amazon EC2 · AWS Systems Manager Session Manager · Python (Flask, Gunicorn, psycopg, boto3) · Docker · PostgreSQL (`psql`) · AWS CLI · PowerShell

**Previous:** [Phase 4: High availability](../phase-4/README.md)
