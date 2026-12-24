# AsynSMS — Batch SMS Push Scheduling System

[中文](README.md) | [English](README.en.md) | [日本語](README.ja.md)

[![Spring Boot](https://img.shields.io/badge/Spring%20Boot-3.5.14-brightgreen)](https://spring.io/projects/spring-boot)
[![Java](https://img.shields.io/badge/Java-21-orange)](https://openjdk.org/projects/jdk/21/)
[![RabbitMQ](https://img.shields.io/badge/RabbitMQ-4.0-ff69b4)](https://www.rabbitmq.com/)
[![Redis](https://img.shields.io/badge/Redis-7-red)](https://redis.io/)
[![MySQL](https://img.shields.io/badge/MySQL-8.0-blue)](https://www.mysql.com/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

**An enterprise-grade batch SMS push scheduling system with reliable message delivery, distributed rate limiting, a dead-letter queue, and real-time progress visualization.**

---

## Table of Contents

- [Highlights](#highlights)
- [System Architecture](#system-architecture)
- [Tech Stack](#tech-stack)
- [Feature List](#feature-list)
- [Quick Start](#quick-start)
- [Usage Guide](#usage-guide)
- [API Documentation](#api-documentation)
- [Database Design](#database-design)
- [Core Technical Deep Dive](#core-technical-deep-dive)
- [Project Structure](#project-structure)
- [Operations & Troubleshooting](#operations--troubleshooting)

---

## Highlights

| Technical Challenge | Implementation |
|---------------------|----------------|
| **Message Reliability** | Publisher Confirm + Manual ACK + Dead Letter Queue — triple protection for zero message loss |
| **Distributed Rate Limiting** | Redis + Lua script implementing a token bucket algorithm, with atomic operations for global consistency across instances |
| **Smart Retry** | Custom retry logic (not Spring's default): failures are republished to avoid queue blocking, up to 3 retries |
| **Data Consistency** | Solves the classic dual-write problem where a consumer cannot read data before the producer's transaction commits (requeue and wait) |
| **Real-Time Progress** | The frontend polls SENDING tasks every 3 seconds and smoothly updates progress bars |
| **Sending Abstraction** | The `SmsSender` interface separates Mock from real gateways; swap one Bean to integrate Alibaba Cloud, Tencent Cloud, or Twilio |

---

## System Architecture

```
                          ┌──────────────────────────────────────────┐
                          │            Docker Compose                │
                          │                                          │
 Browser                  │  ┌─────────┐  ┌────────┐  ┌─────────┐  │
 :8080 ──────────────────┼─→│  App    │  │ Redis  │  │ RabbitMQ│  │
                          │  │ :8080   │  │ :6379  │  │ :5672   │  │
                          │  │ Spring  │  │        │  │ :15672  │  │
                          │  │ Boot    │  │ Token  │  │  Mgmt   │  │
                          │  └───┬─────┘  │ Bucket │  │   UI    │  │
                          │      │        └────────┘  └───┬─────┘  │
                          │      │                         │        │
                          │  ┌───┴───┐               ┌─────┴─────┐ │
                          │  │ MySQL │               │ sms.queue │ │
                          │  │ :3306 │               │  (DLX)→   │ │
                          │  │ 6 tbls │               │ sms.dlq   │ │
                          │  └───────┘               └───────────┘ │
                          └──────────────────────────────────────────┘
```

**Message Flow:**

```
POST /api/tasks
      │
      ▼
TaskService (split phones → detail rows, blacklist/unsubscribe filtering)
      │
      ▼
MessageProducer (publish each message to sms.exchange → sms.queue)
      │
      ▼
SmsConsumer (token bucket rate limiting → MockSmsSender)
      │
      ├─ Success ──→ markDetailSuccess + basicAck
      │
      ├─ Failure (retryCount<3) ──→ markDetailRetry + retrySend + basicAck
      │
      └─ Failure (retryCount≥3) ──→ markDetailFail + basicNack → sms.dlq
```

---

## Tech Stack

| Layer | Technology | Notes |
|-------|------------|-------|
| **Framework** | Spring Boot 3.5.14 | Latest stable release, Java 21 |
| **Database** | MySQL 8.0 | JPA + Hibernate auto schema management |
| **Message Queue** | RabbitMQ 4.0 | Dead-letter exchange + manual ACK |
| **Cache** | Redis 7 | Lua script token bucket rate limiter |
| **Frontend** | Thymeleaf + Bootstrap 5 | Single-page app with tabbed layout |
| **Build** | Maven + Docker multi-stage | No local Maven installation required |
| **Encryption** | AES-256 (JCA) | Encrypted storage for API keys |
| **CSV** | Jackson CSV | Failure detail export (UTF-8 BOM) |

---

## Feature List

- [x] Operations staff can create push tasks (phone upload / select from virtual users / template variables / scheduled sending)
- [x] Tasks are split into detail records and enqueued asynchronously
- [x] Manual ACK + retry (up to 3 times) + dead-letter queue
- [x] Global rate limiting (Redis Lua token bucket, default 10 per second)
- [x] Blacklist management (add/remove/list)
- [x] Unsubscribe management (add/remove/list)
- [x] Real-time progress visualization (progress bar + 3-second auto polling)
- [x] Send detail view (status / retry count / failure reason)
- [x] Failure detail export (CSV, UTF-8 BOM for Excel compatibility)
- [x] Encrypted API key storage (AES-256)
- [x] Full send log traceability
- [x] One-command startup with Docker Compose

---

## Quick Start

### Prerequisites

- Docker Desktop (with Docker Compose v2)
- 8GB+ available memory
- Ports 8080, 3306, 6379, 5672, 15672 must be free

### Start

```bash
# 1. Clone the project
git clone <your-repo-url>
cd AsynSMS

# 2. One-command start (first run downloads images + builds, ~2-3 minutes)
docker compose up -d

# 3. Verify
curl http://localhost:8080/actuator/health
# Returns {"status":"UP"}

# 4. Open in browser
# Main UI:    http://localhost:8080
# RabbitMQ:   http://localhost:15672  (asynsms / asynsms123)
# MySQL:      localhost:3306          (asynsms / asynsms123)
```

### Stop

```bash
docker compose down        # keep data
docker compose down -v     # wipe data
```

---

## API Documentation

### Task Management

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/tasks` | Create a task (auto split + enqueue) |
| `GET` | `/api/tasks` | List tasks (with progress percentage) |
| `GET` | `/api/tasks/{id}` | Get task details |
| `POST` | `/api/tasks/{id}/cancel` | Cancel a task |
| `GET` | `/api/tasks/{id}/details` | List send details |
| `GET` | `/api/tasks/{id}/export-failures` | Export failure details as CSV |

### Blacklist Management

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/blacklist` | List blacklist entries |
| `POST` | `/api/blacklist` | Add a blacklist entry `{"phone":"...", "reason":"..."}` |
| `DELETE` | `/api/blacklist/{id}` | Delete a blacklist entry |

### Unsubscribe Management

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/unsubscribe` | List unsubscribed numbers |
| `POST` | `/api/unsubscribe` | Add an unsubscribed number |
| `DELETE` | `/api/unsubscribe/{id}` | Delete an unsubscribed number |

### Other

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/virtual-users` | List virtual users |
| `GET` | `/` | Frontend main page |
| `GET` | `/actuator/health` | Health check |

### Example: Create a Task

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "taskName": "Double 11 Promotion Notice",
    "templateContent": "【AsynSMS】Dear {name}, 50% off everything for Double 11! Reply T to unsubscribe",
    "phones": ["13800010001", "13800010002", "13800010003"],
    "scheduledAt": null
  }'
```

---

## Database Design

```
sms_task         SMS task master table
├── id, task_name, template_content
├── total_count, success_count, fail_count
├── status (PENDING/SENDING/COMPLETED/CANCELLED)
└── scheduled_at, created_at, updated_at

sms_detail       Send detail table
├── id, task_id (FK→sms_task), phone, content
├── status (PENDING/SUCCESS/FAIL/SKIPPED)
├── retry_count, fail_reason, sent_at
└── created_at

virtual_user     Virtual users table (seed data x10)
blacklist        Blacklist table
unsubscribe      Unsubscribe table
api_credential   API credential table (AES-256 encrypted)
```

---

## Core Technical Deep Dive

### 1. Message Reliability

```java
// RabbitMQConfig.java — publisher confirm + returns handling
template.setConfirmCallback((correlationData, ack, cause) -> { ... });
template.setReturnsCallback(returned -> { ... });

// application.yml
spring.rabbitmq.publisher-confirm-type: correlated   // publisher confirms
spring.rabbitmq.publisher-returns: true              // unroutable returns
spring.rabbitmq.listener.simple.acknowledge-mode: manual  // manual ACK
```

**Flow diagram:**
```
Publisher ──→ Exchange ──→ Queue ──→ Consumer
   │              │          │           │
   └─ Confirm ────┘          │           │
                              │           ├─ basicAck (success)
                              │           └─ basicNack (failure → DLQ)
                              │
               Unroutable → Return Callback
```

### 2. Token Bucket Rate Limiting (Redis Lua)

```lua
-- Atomically acquire tokens
local tokens = redis.call('HMGET', key, 'tokens', 'last_refill')
-- Refill tokens based on elapsed time
tokens = math.min(capacity, tokens + (elapsed * rate / 1000))
if tokens >= requested then
    tokens = tokens - requested
    allowed = 1
end
redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
```

### 3. Dead Letter Queue Design

```
sms.queue arguments:
  x-dead-letter-exchange: sms.dlx.exchange
  x-dead-letter-routing-key: sms.dlq

Consumption failure → basicNack(requeue=false) → automatically routed to sms.dlq
```

### 4. Data Consistency Guarantee

For the issue where a consumer cannot read data because the producer transaction has not committed yet:
```java
// SmsConsumer.java — consumer-side protection
if (detailOpt.isEmpty()) {
    Thread.sleep(200);          // wait for producer transaction to commit
    channel.basicNack(..., true); // requeue and retry
    return;
}
```

---

## Project Structure

```
AsynSMS/
├── docker-compose.yml           # MySQL + Redis + RabbitMQ + App
├── Dockerfile                   # Maven multi-stage build
├── pom.xml                      # Spring Boot 3.5.14
├── settings.xml                 # Maven Aliyun mirror
├── sql/init.sql                 # 6 tables + seed data
├── src/main/java/com/asynsms/
│   ├── AsynSmsApplication.java  # Application entry point
│   ├── config/                  # RabbitMQ / Redis configuration
│   ├── entity/                  # 6 entities + 2 enums
│   ├── repository/              # 6 JPA repositories
│   ├── dto/                     # 5 data transfer objects
│   ├── controller/              # 6 controllers
│   ├── service/                 # 4 core services
│   ├── component/               # RateLimiter (Redis Lua)
│   └── sms/                     # SmsSender interface + Mock implementation
├── src/main/resources/
│   ├── application.yml          # Full configuration
│   ├── application-docker.yml   # Docker override configuration
│   └── templates/index.html     # Frontend single-page app
└── src/test/
```

**Code stats: 44 files, ~3000 lines of code**

---

## Usage Guide

### 1. Deployment

```bash
# Clone and start
git clone <your-repo-url>
cd AsynSMS
docker compose up -d

# Verify
curl http://localhost:8080/actuator/health
# Returns {"status":"UP"} when startup succeeds
```

Open `http://localhost:8080` in a browser to access the main UI.

### 2. Create a Push Task

**Via the Web UI:**
1. Open the main UI, and fill in the task name and SMS content in the "Task Management" tab
2. Enter phone numbers manually (one per line), or click "Select from Virtual Users" to pick from the 10 built-in test users
3. SMS content supports the `{name}` template variable, replaced with the user's name at send time
4. Optionally set a scheduled send time; leave blank to send immediately
5. Click "Create Task"

**Via API:**
```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "taskName": "Promotion Notice",
    "templateContent": "【AsynSMS】Dear {name}, 50% off everything! Reply T to unsubscribe",
    "phones": ["13800010001", "13800010002", "13800010003"],
    "scheduledAt": null
  }'
```

### 3. View Send Progress

- The task list refreshes automatically every 3 seconds, updating progress bars in real time
- Click the eye icon on a task row to view each detail's send status (SUCCESS / FAIL / SKIPPED)
- Status meanings:
  - **SUCCESS** — sent successfully
  - **FAIL** — exceeded max retries (3), moved to the dead-letter queue
  - **SKIPPED** — the number is in the blacklist or unsubscribe list; sending was skipped
  - **PENDING** — waiting to be sent

### 4. Manage the Blacklist

Switch to the "Blacklist" tab:
- **Add**: enter a phone number and reason; the number will be skipped automatically in all subsequent tasks
- **Delete**: remove from the blacklist; subsequent tasks will send normally

```bash
# Via API
curl -X POST http://localhost:8080/api/blacklist \
  -H "Content-Type: application/json" \
  -d '{"phone":"13800010099","reason":"User complained about spam"}'

curl -X DELETE http://localhost:8080/api/blacklist/1
```

### 5. Manage Unsubscribes

Switch to the "Unsubscribe" tab:
- Works like the blacklist, for cases where users actively reply to unsubscribe
- Unsubscribed numbers are also filtered automatically when tasks are created

### 6. Export Failure Details

- When a task has failures > 0, a download button appears in the task list
- Click to export a CSV file containing phone number, status, retry count, failure reason, and send time
- The CSV uses UTF-8 BOM so Chinese text displays correctly when opened directly in Excel

```bash
# Via API
curl -O http://localhost:8080/api/tasks/1/export-failures
```

### 7. Monitoring & Debugging

| Address | Description | Account / Password |
|---------|-------------|--------------------|
| `http://localhost:8080` | Main UI | — |
| `http://localhost:15672` | RabbitMQ Management UI | `asynsms` / `asynsms123` |
| `http://localhost:8080/actuator/health` | Health check | — |

The RabbitMQ Management UI shows the `sms.queue` throughput and the message backlog of the `sms.dlq` dead-letter queue.

### 8. Configuration Tuning

Edit `src/main/resources/application-docker.yml` and rebuild the App container:

```yaml
sms:
  mock:
    success-rate: 0.85     # Simulated success rate: 0.3 (more failures) ~ 1.0 (all succeed)
    delay-ms: 10           # Simulated send delay (ms)
  rate-limit:
    permits-per-second: 10 # Global rate limit (messages/second)
  max-retry: 3             # Maximum retry attempts
```

```bash
docker compose up -d --build app
```

### 9. Stop & Clean Up

```bash
docker compose down        # stop services, keep data
docker compose down -v     # stop services and wipe all data
```

---

## Operations & Troubleshooting

Trilingual backend operations & troubleshooting runbooks (RabbitMQ DLX/DLQ, Redis Lua rate limiting, MySQL diagnostics, Docker Compose health checks):

- Chinese: [docs/troubleshooting.md](docs/troubleshooting.md)
- English: [docs/troubleshooting.en.md](docs/troubleshooting.en.md)
- Japanese: [docs/troubleshooting.ja.md](docs/troubleshooting.ja.md)

---

## License

MIT — free to use, modify, and distribute.

---

**Spring Boot + RabbitMQ + Redis + Docker**
