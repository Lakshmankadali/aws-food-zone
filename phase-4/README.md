# Phase 4: High Availability with ALB and Auto Scaling

Part of **[Food Zone on AWS](../README.md)**.

**Goal:** make Food Zone reachable by real users while the servers stay private, survive the loss of a server or an Availability Zone, and add servers automatically under load.

**Status:** ✅ Completed 4 Dec 2026 · **Region:** eu-north-1 (Stockholm) · **Cost:** ALB, NAT gateway and up to 4 t3.micro instances for a few hours, deleted the same day

---

## Architecture

```mermaid
flowchart TB
    Users((Users)) -->|HTTP 80| ALB
    subgraph VPC["VPC 10.0.0.0/16"]
      subgraph Public["Public subnets (1a, 1b)"]
        ALB[Application Load Balancer<br/>foodzone-alb-sg: 80 from anywhere]
        NAT[NAT gateway]
      end
      subgraph ASG["Auto Scaling group: min 2, desired 2, max 4"]
        A["EC2 in private subnet 1a<br/>10.0.11.0/24"]
        B["EC2 in private subnet 1b<br/>10.0.12.0/24"]
      end
    end
    ALB -->|"target group, health check /health"| A
    ALB --> B
    A -. "outbound only (SSM agent, packages)" .-> NAT
    B -.-> NAT
```

| Component | Configuration | Why |
|---|---|---|
| ALB `foodzone-alb` | Internet-facing, public subnets in 2 AZs, listener HTTP 80 → forward | One public entry point, servers stay private |
| Target group `foodzone-tg` | HTTP 80, health check `/health` every 15 s, 2 checks to change state, deregistration delay 30 s | Uses the `/health` endpoint built into the Phase 2 Nginx config |
| Security groups | ALB SG: 80 from `0.0.0.0/0`. App SG: 80 **only from the ALB SG** (security group referencing) | Users cannot reach instances directly |
| Launch template `foodzone-lt` | Phase 2 AMI `foodzone-web-v1`, t3.micro, app SG, `foodzone-ec2-role`, IMDSv2 required | The AMI already contains Docker and the app, so new instances serve in seconds with no user data |
| Auto Scaling group `foodzone-asg` | Private subnets in 1a and 1b, min 2 / desired 2 / max 4, health check type **ELB**, grace period 120 s | Spreads instances across AZs and replaces instances the ALB marks unhealthy |
| Scaling policy | Target tracking, average CPU 30% (low on purpose so the lab triggers quickly) | Auto Scaling creates and manages the CloudWatch alarms |

All resources were created with the AWS CLI. [`foodzone-vars-p4.ps1`](./foodzone-vars-p4.ps1) reloads the Phase 4 IDs by name, [`lt-data.json`](./lt-data.json) is the launch template data and [`cpu-target.json`](./cpu-target.json) is the scaling policy.

---

## Tests

### 1. Empty target group
Before the Auto Scaling group existed, the ALB returned **503 Service Temporarily Unavailable** (`Server: awselb/2.0`): the listener worked but had no targets. After the group launched two healthy instances, the same URL returned **200 OK** and served Food Zone.

### 2. Self-healing
I terminated the instance in eu-north-1a while polling the ALB every 5 seconds for 3 minutes.

| Result | |
|---|---|
| Requests | **36 of 36 returned 200 OK** |
| Auto Scaling activity | `Terminating EC2 instance` then `Launching a new EC2 instance`, placed in eu-north-1a again to keep the AZs balanced |

### 3. Scale out
I ran `stress-ng --cpu 2` on one instance (average CPU across two instances about 50%, target 30%).

| Result | |
|---|---|
| CloudWatch | The target tracking `AlarmHigh` alarm fired |
| Auto Scaling group | Desired capacity went from **2 to 4** (the max size), new instances registered with the target group automatically |

I did not wait for scale in (target tracking scales in slowly by design) and cleaned up to stop hourly charges.

---

## Problems I hit and how I solved them

| Problem | Cause | Fix | Lesson |
|---|---|---|---|
| Session Manager `TargetNotConnected` on both new instances, while the website worked | The private route table had no `0.0.0.0/0 → NAT` route: the `create-route` in step 1 had not taken effect, and my check only looked at the `local` row | Checked each link (instance role, route table, NAT state, security group egress, NACL). Found the missing route and added it; the SSM agent came online without a reboot | Website traffic and management traffic take different paths. Read the exact row, not just the word "active" |
| First `curl` showed `000` | My test command's `-o NUL` output handling, not the ALB: `curl -v` showed a 503 from the ALB | Switched to `curl -I` and read the status line | Separate tool problems from system problems with verbose output |
| `stress-ng` aborted: temp path not writable | Session Manager starts in a directory the user cannot write to | `cd /tmp` first | Same issue as Phase 2 |
| Commands seemed to give "no output" | `$x = aws ...` stores output instead of printing it | Print each variable after creating it | Verify every value before using it |

---

## Clean-up

Deleted the Auto Scaling group with `--force-delete` (terminates its instances and removes the scaling policy and its alarms), the ALB (and its listener), the NAT route, the NAT gateway and the Elastic IP. Verified that no Auto Scaling groups, load balancers, NAT gateways, Elastic IPs or running instances remained.

Kept (no hourly cost): VPC, subnets, target group, launch template, security groups, AMI.

---

## What I learned

- Vertical vs horizontal scaling, high availability vs fault tolerance vs elasticity.
- ALB building blocks: listener, target group, health check, deregistration delay; ALB vs NLB vs GWLB.
- Security group referencing to lock instances to the load balancer.
- Launch templates and why a baked AMI makes scaling fast.
- Auto Scaling group sizing, ELB health checks, grace periods and target tracking policies.
- Proving high availability with a failure test instead of assuming it.

## What I would do in production

- HTTPS listener with an ACM certificate and a Route 53 domain, redirecting HTTP to HTTPS.
- One NAT gateway per AZ (I used one to save cost), or VPC endpoints for Systems Manager.
- A higher CPU target (50 to 70%), an HTTP load test tool, and instance refresh for zero-downtime deploys of new launch template versions.

## Services and tools used

Elastic Load Balancing (ALB) · Target groups · Amazon EC2 Auto Scaling · Launch templates · Amazon CloudWatch · Amazon VPC · NAT gateway · AWS Systems Manager Session Manager · AWS CLI · PowerShell · stress-ng

**Previous:** [Phase 3: Custom VPC](../phase-3/README.md) · **Next:** [Phase 5: Database and API](../phase-5/README.md)
