# AsynSMS Backend Operations & Troubleshooting Runbook

> Scope: current codebase in this repository (Spring Boot 3.5.14 / Java 21 / MySQL 8.0 / Redis 7 / RabbitMQ 4.0 / Docker Compose).  
> Principles: **observe read-only first, then localize, and only then consider changes**. All commands in this document can be run read-only; operations that delete data, delete queues, or wipe volumes are marked with warnings — do not run them without confirmation.  
> Languages: [中文](troubleshooting.md) | [English](troubleshooting.en.md) | [日本語](troubleshooting.ja.md)

## Table of Contents

- [0. Fast Triage Path](#0-fast-triage-path)
- [1. RabbitMQ DLX / DLQ Backlog & Dead-Letter Inspection](#1-rabbitmq-dlx--dlq-backlog--dead-letter-inspection)
- [2. Redis Lua Rate Limiter & Connection Failures](#2-redis-lua-rate-limiter--connection-failures)
- [3. MySQL Schema, Queries & Diagnostics](#3-mysql-schema-queries--diagnostics)
- [4. Docker Compose Startup & Health Check Triage](#4-docker-compose-startup--health-check-triage)
- [5. Read-Only Diagnostic Command Cheat Sheet](#5-read-only-diagnostic-command-cheat-sheet)

---

## 0. Fast Triage Path

1. **Check container status and health**: `docker compose ps` — confirm the four containers `asynsms-mysql`, `asynsms-redis`, `asynsms-rabbitmq`, and `asynsms-app` are all `healthy` / `Up`.
2. **Check the application health endpoint**: `curl http://localhost:8080/actuator/health` — should return `{"status":"UP"}` (`management.endpoints.web.exposure.include` only exposes `health,info`).
3. **Check application logs**: `docker compose logs --tail=200 app` and search for these keywords:
   - `Rate limit acquire timeout after ...ms` / `Rate limit timeout, requeue detailId=...` → see Section 2
   - `Detail not found (tx not committed?), requeue` → see Section 1
   - `Max retry reached` / `超过最大重试次数` → see Section 1
   - `Task stuck, re-enqueue pending details` / `is not in PENDING status, skip enqueue` → see Sections 1 and 3
4. **Check middleware backlog**: RabbitMQ Management UI at `http://localhost:15672` (account in `docker-compose.yml`) for `sms.queue` and `sms.dlq`; Redis for `sms:rate-limit:bucket`; MySQL for `sms_task` / `sms_detail`.

---

## 1. RabbitMQ DLX / DLQ Backlog & Dead-Letter Inspection

### 1.1 Actual Topology (from `RabbitMQConfig.java`)

| Object | Name | Notes |
|--------|------|-------|
| Main exchange | `sms.exchange` | DirectExchange |
| Main queue | `sms.queue` | durable; queue arguments `x-dead-letter-exchange=sms.dlx.exchange`, `x-dead-letter-routing-key=sms.dlq` |
| Main binding | `sms.exchange` --(`sms.send`)--> `sms.queue` | Routing key used by the producer |
| Dead-letter exchange | `sms.dlx.exchange` | DirectExchange |
| Dead-letter queue | `sms.dlq` | durable; bound with routing key `sms.dlq` |

Related Spring AMQP settings (`application.yml`): `publisher-confirm-type: correlated`, `publisher-returns: true`, `template.mandatory: true`, `listener.simple.acknowledge-mode: manual`, `prefetch: 1`, `retry.enabled: false`, `default-requeue-rejected: false`.

`SmsMessage` payload fields: `detailId`, `taskId`, `phone`, `content`, `retryCount`.

### 1.2 Consumption & Dead-Letter Path (from `SmsConsumer.java`, `MessageProducer.java`)

| Scenario | Code behavior | Queue result |
|----------|---------------|--------------|
| `sms_detail` row not found (producer transaction not yet committed) | Logs `Detail not found (tx not committed?), requeue`, `Thread.sleep(200)`, then `basicNack(requeue=true)` | Returned to `sms.queue` for redelivery |
| Detail already `SUCCESS` or `FAIL` | Idempotent skip, `basicAck` | Removed from `sms.queue`, no resend |
| `smsSender.send` fails (`success=false`) | `markDetailRetry` (`retry_count+1`, records `fail_reason`) → `retrySend` (increments `retryCount`, republishes to `sms.exchange` / `sms.send`) → `basicAck` original message | New message enters `sms.queue`; **does NOT enter DLQ** |
| Sending throws an exception | `markDetailRetry("发送异常: ...")` → `retrySend` → `basicAck` | Same as above; new message enters `sms.queue` |
| Message has `retryCount >= sms.max-retry` (default 3) | `markDetailFail(..., "超过最大重试次数(3)", retryCount)` → `basicNack(requeue=false)` | Routed via `sms.dlx.exchange` into `sms.dlq` |
| No token acquired within 5 seconds | `log.warn("Rate limit timeout, requeue detailId=...")` → `basicNack(requeue=true)` | Returned to `sms.queue`, **does NOT enter DLQ** (see Section 2) |

> Key fact: **Only `basicNack(requeue=false)` for messages with `retryCount >= max-retry` enters `sms.dlq`**. Rate-limit timeouts use `requeue=true`, so they show up as repeated deliveries in `sms.queue`, not as DLQ growth.  
> Also: the codebase has no listener on `sms.dlq` and no automatic dead-letter replay endpoint; messages in the DLQ accumulate until handled manually.

### 1.3 Read-Only Inspection Commands

```bash
# Queue backlog, unacknowledged count, consumer count (rabbitmqctl inside the container)
docker compose exec rabbitmq rabbitmqctl list_queues -p / name messages messages_ready messages_unacknowledged consumers

# Inspect queue arguments to confirm DLX configuration exists
docker compose exec rabbitmq rabbitmqctl list_queues -p / name arguments

# Inspect exchanges and bindings
docker compose exec rabbitmq rabbitmqctl list_exchanges -p / name type durable
docker compose exec rabbitmq rabbitmqctl list_bindings -p / source_name destination_name routing_key

# Inspect rejection/dead-letter statistics (if enabled)
docker compose exec rabbitmq rabbitmqctl list_queues -p / name message_stats.publish message_stats.deliver_get message_stats.redeliver
```

RabbitMQ Management HTTP API (read-only; use the RabbitMQ account from `docker-compose.yml`; `-u` prompts for the password so it is not written to shell history):

```bash
# Queue details (including arguments, messages, messages_unacknowledged)
curl -u asynsms http://localhost:15672/api/queues/%2F/sms.queue
curl -u asynsms http://localhost:15672/api/queues/%2F/sms.dlq

# Non-destructive message peek: ackmode=ack_requeue_true puts messages back, nothing is consumed
curl -u asynsms -X POST http://localhost:15672/api/queues/%2F/sms.dlq/get \
  -H "content-type: application/json" \
  -d '{"count":5,"ackmode":"ack_requeue_true","encoding":"auto"}'
```

Management UI caution: when using **Get messages** on `sms.dlq`, preview with a requeue mode (e.g. `Nack message requeue true` / `Ack message requeue true` depending on version), never `Ack` / `Nack requeue false`, otherwise messages are actually deleted.

### 1.4 Triage Decision Table

| Symptom | Check first | Suggested action (non-destructive first) |
|---------|-------------|------------------------------------------|
| `sms.queue` ready keeps growing, `consumers` is 0 | Is the app up and connected to RabbitMQ (`docker compose logs app`)? | Recover the app/network first; do not purge the queue |
| `sms.queue` `unacknowledged` stays > 0 | Is the consumer stuck in rate limiting, SMS delay, or Redis/DB failure? With `prefetch=1`, each consumer has at most 1 unacked message | Resolve downstream blocking via Sections 2 and 3; restart the app container only if needed so unacked messages are redelivered |
| `sms.queue` redelivers repeatedly without DLQ growth | Look for `Detail not found` (transaction timing) or `Rate limit timeout` in logs | The former usually self-heals on retry; if persistent, check DB connectivity/transactions. For the latter, adjust the rate limit (Section 2) |
| `sms.dlq` grows | Logs `Max retry reached`; `sms_detail.status='FAIL'` with `fail_reason='超过最大重试次数(3)'` | Verify detail status in MySQL first, then decide whether to replay manually; **do not delete the queue or purge the DLQ** |
| Queue declaration fails at startup with `PRECONDITION_FAILED` | The persistent volume already has a queue with the same name but different arguments (e.g. missing `x-dead-letter-exchange`) | Verify arguments, assess the impact of stopping/rebuilding the queue, then act; do not casually delete queues while running |
| Producer logs `[CONFIRM FAIL]` or `[RETURN]` | Were `sms.exchange` or the `sms.send` → `sms.queue` binding altered? Mandatory routing failures trigger Returns | Restore the topology (declared automatically on app startup); do not manually rename queues |

### 1.5 Notes on Manual DLQ Replay

Because the repository provides **no replay API**, manual replay requires care around idempotency:

1. First check `sms_detail.status` in MySQL. If the detail is already `FAIL`, `SmsConsumer` idempotently skips it with `basicAck` (and a message whose `retryCount >= max-retry` will be `basicNack`ed back to the DLQ). **Simply republishing a DLQ message to `sms.exchange` / `sms.send` will not resend the SMS.**
2. To truly retry, after business approval reset the corresponding `sms_detail` `status` to `PENDING` and `retry_count` to 0 (**a write operation**; back up and confirm the blast radius first), then republish to `sms.exchange` / `sms.send` with a valid JSON payload (`detailId`, `taskId`, `phone`, `content`, `retryCount`), or use RabbitMQ Shovel / the Management UI to republish.
3. Do not bulk-replay before fixing the root cause (gateway, template, phone numbers), or the DLQ will fill up again.

---

## 2. Redis Lua Rate Limiter & Connection Failures

### 2.1 Implementation Details (from `RateLimiter.java`, `RedisConfig.java`, `application.yml`)

- Redis key: `sms:rate-limit:bucket` (Hash with fields `tokens`, `last_refill`; the script runs `EXPIRE key 60` on every call, so the key expires after 60s idle and is recreated full on the next call).
- Bucket capacity: constant `CAPACITY = 20` (roughly 2 seconds of tokens, allowing short bursts).
- Rate: `sms.rate-limit.permits-per-second`; defaults to 10 in both `application.yml` and `application-docker.yml` (the docker profile inherits the value from `application.yml` unless overridden).
- Script: `HMGET` → refill by `elapsed * rate / 1000` (capped at capacity) → deduct if enough and return 1 → `HMSET` → `EXPIRE 60`, executed atomically by Redis.
- Consumer call: `rateLimiter.acquire(5000)` in `SmsConsumer`; internally `tryAcquire()` loops with `Thread.sleep(50)` until timeout and logs `Rate limit acquire timeout after 5000ms`; the consumer then logs `Rate limit timeout, requeue detailId=...` and calls `basicNack(requeue=true)`.
- Time source: `now` in the script is passed from the application as `System.currentTimeMillis()` (ARGV[3]); `elapsed = max(0, now - last_refill)`.
- Connection settings: `spring.data.redis.host` (default `localhost`; `redis` under the docker profile), `port: 6379`, `timeout: 3000ms`, Lettuce pool `max-active: 16`, `max-idle: 8`, `min-idle: 2`. All serializers are `StringRedisSerializer`.

### 2.2 Read-Only Inspection Commands

```bash
# Connectivity (same as docker-compose healthcheck)
docker compose exec redis redis-cli ping

# Token bucket state: key may be absent (not yet used, or expired after 60s TTL)
docker compose exec redis redis-cli TYPE sms:rate-limit:bucket
docker compose exec redis redis-cli HGETALL sms:rate-limit:bucket
docker compose exec redis redis-cli TTL sms:rate-limit:bucket

# Basic Redis status
docker compose exec redis redis-cli INFO clients
docker compose exec redis redis-cli INFO stats
docker compose exec redis redis-cli SLOWLOG GET 10
```

Expected `HGETALL` fields: `tokens` (remaining tokens, numeric string) and `last_refill` (millisecond timestamp string from the last refill).

### 2.3 Common Failures & Handling

| Symptom / Log | Likely root cause | Suggested action |
|---------------|-------------------|------------------|
| Many `Rate limit acquire timeout after 5000ms` + `Rate limit timeout, requeue detailId=...`; `sms.queue` ready/redeliver high, `sms.dlq` not growing | Enqueue rate exceeds `permits-per-second` (default 10/s), or the bucket is shared and drained across instances | Confirm peak throughput; tune `sms.rate-limit.permits-per-second` (edit `application.yml` / `application-docker.yml`, then rebuild/restart the app: `docker compose up -d --build app`). Watch consumption rate and `messages_unacknowledged`; do not delete the Redis key to "speed things up" |
| With multiple app instances, refill looks wrong and `last_refill` in `HGETALL` never advances | The script uses application-side `System.currentTimeMillis()`; clock skew across instances makes `elapsed` too small (or clamped to 0 via `math.max(0, ...)`) | Synchronize host clocks via NTP; then check `tokens` / `last_refill` again |
| Logs show `RedisConnectionFailureException` / `Unable to connect to Redis`, or Lettuce connection failure at startup | Redis container not healthy, wrong port/network, wrong profile (local run without docker profile connects to `localhost:6379`; inside containers `SPRING_PROFILES_ACTIVE=docker` is required to reach `redis:6379`) | Run `docker compose ps`, `docker compose logs redis`; ensure `asynsms-redis` is healthy, port 6379 is free, and the app uses the docker profile. When Redis is down, `SmsConsumer` throws at `rateLimiter.acquire`, the message is not ACKed; after recovery watch unacked/repeated deliveries in `sms.queue`; do not delete the queue |
| `sms:rate-limit:bucket` missing / `TTL` around 60 | Normal: created lazily on first request and TTL reset to 60s after each script run | No action needed; do not hand-write `tokens` |
| Redis memory/connection anomalies | Pool is fixed at `max-active: 16`, `max-idle: 8`, `min-idle: 2`; check `INFO clients` for saturation and suspect connection leaks (external tools, etc.) | Base decisions on logs and `INFO`; pool changes require config edits plus app rebuild/restart |
| Rate limiting feels "too strict" or "too loose" | Bucket capacity is fixed at 20 independent of `permits-per-second`; a burst can consume at most 20 tokens | Evaluate `permits-per-second` against business traffic; this is by design, not a fault |

> Reminder: rate-limit timeouts use `basicNack(requeue=true)`. Prolonged timeouts create a hot-redelivery loop in `sms.queue` and occupy the single `prefetch=1` slot. Fix the rate or downstream issue rather than deleting the Redis key.

---

## 3. MySQL Schema, Queries & Diagnostics

### 3.1 Real Table Schema & Indexes (from `sql/init.sql` and JPA entities)

Database name: `asynsms` (`MYSQL_DATABASE` in `docker-compose.yml`; connection URLs in `application*.yml` also use `asynsms`). All tables are `InnoDB` with `utf8mb4`. Hibernate uses `ddl-auto: update`, so startup may adjust the schema; `application.yml` sets `show-sql: false`, `open-in-view: false`; Hikari pool is `minimum-idle: 5`, `maximum-pool-size: 20`.

| Table | Exact columns | Constraints / indexes |
|-------|---------------|-----------------------|
| `sms_task` | `id`, `task_name`, `template_content`, `total_count`, `success_count`, `fail_count`, `status`, `scheduled_at`, `created_at`, `updated_at` | PK `id`; `status` values `PENDING` / `SENDING` / `COMPLETED` / `CANCELLED`; indexes `idx_status(status)`, `idx_created_at(created_at)` |
| `sms_detail` | `id`, `task_id`, `phone`, `content`, `status`, `retry_count`, `fail_reason`, `sent_at`, `created_at` | PK `id`; `status` values `PENDING` / `SUCCESS` / `FAIL` / `SKIPPED`; indexes `idx_task_id(task_id)`, `idx_status(status)`, `idx_phone(phone)`; FK `fk_detail_task(task_id)` → `sms_task(id)` `ON DELETE CASCADE` |
| `virtual_user` | `id`, `name`, `phone`, `email`, `created_at` | Unique index `uq_phone(phone)`; 10 seed rows |
| `blacklist` | `id`, `phone`, `reason`, `created_at` | Unique index `uq_phone(phone)`; 1 seed row (`13800010099`) |
| `unsubscribe` | `id`, `phone`, `reason`, `created_at` | Unique index `uq_phone(phone)` |
| `api_credential` | `id`, `provider_name`, `api_key`, `api_secret`, `endpoint_url`, `is_active`, `created_at`, `updated_at` | `api_key` / `api_secret` stored encrypted; **never select or export these two columns during troubleshooting** |

Additional facts:
- `sql/init.sql` begins with `SET NAMES utf8mb4;` (fix for Bug #1 in `TEST-REPORT.md`), preventing double-encoding of Chinese seed data during MySQL container initialization.
- `sql/init.sql` is mounted at `/docker-entrypoint-initdb.d/init.sql` and **only runs on first initialization when the `mysql-data` volume is empty**; editing `init.sql` later has no effect on an existing volume.
- Task progress is `progressPercent = (success_count + fail_count) * 100 / total_count` (`TaskResponse.from`). `SKIPPED` details are not counted in the numerator, so a task containing skipped numbers may show less than 100% when completed — this is the current behavior.

### 3.2 Read-Only Connection & Status Checks

```bash
# Container and health status (healthcheck is mysqladmin ping)
docker compose ps mysql
docker inspect --format '{{.State.Health.Status}}' asynsms-mysql

# Open the MySQL client (-p prompts for the password, keeping it out of shell history)
docker compose exec mysql mysql -u asynsms -p asynsms

# Inside mysql>:
SHOW DATABASES;
SHOW TABLES;
SHOW CREATE TABLE sms_detail;
SHOW INDEX FROM sms_detail;
SHOW VARIABLES LIKE 'character_set%';
SHOW PROCESSLIST;
```

### 3.3 Common Read-Only Diagnostic SQL

```sql
-- 1) Tasks stuck in SENDING (cross-check the 30s TaskScanScheduler recovery logic)
SELECT id, task_name, total_count, success_count, fail_count, status,
       scheduled_at, created_at, updated_at
FROM sms_task
WHERE status = 'SENDING'
ORDER BY updated_at ASC;

-- 2) Unprocessed details in stuck tasks (focus when updated_at is older than 2 minutes)
SELECT task_id, status, COUNT(*) AS cnt
FROM sms_detail
WHERE task_id IN (SELECT id FROM sms_task WHERE status = 'SENDING')
GROUP BY task_id, status;

-- 3) PENDING scheduled tasks whose time has arrived but not yet enqueued (scheduler scans every 5s)
SELECT id, task_name, scheduled_at, created_at
FROM sms_task
WHERE status = 'PENDING'
  AND scheduled_at IS NOT NULL
  AND scheduled_at <= NOW()
ORDER BY scheduled_at ASC;

-- 4) Failed details and retry state (cross-check against the DLQ)
SELECT id, task_id, phone, status, retry_count, fail_reason, sent_at
FROM sms_detail
WHERE status = 'FAIL'
ORDER BY retry_count DESC, id DESC
LIMIT 50;

-- 5) Retry count distribution and failure reason aggregation
SELECT retry_count, fail_reason, COUNT(*) AS cnt
FROM sms_detail
WHERE status = 'FAIL'
GROUP BY retry_count, fail_reason
ORDER BY cnt DESC;

-- 6) Per-task progress and skipped count reconciliation
SELECT t.id, t.task_name, t.status, t.total_count, t.success_count, t.fail_count,
       SUM(d.status = 'SUCCESS') AS detail_success,
       SUM(d.status = 'FAIL')    AS detail_fail,
       SUM(d.status = 'SKIPPED') AS detail_skipped,
       SUM(d.status = 'PENDING') AS detail_pending
FROM sms_task t
LEFT JOIN sms_detail d ON d.task_id = t.id
GROUP BY t.id, t.task_name, t.status, t.total_count, t.success_count, t.fail_count
ORDER BY t.id DESC
LIMIT 20;

-- 7) Blacklist / unsubscribe filtering check
SELECT id, phone, reason, created_at FROM blacklist ORDER BY id DESC LIMIT 20;
SELECT id, phone, reason, created_at FROM unsubscribe ORDER BY id DESC LIMIT 20;

-- 8) Seed data and encoding spot-check (check HEX and connection charset if garbled)
SELECT id, name, phone, HEX(name) AS name_hex FROM virtual_user ORDER BY id;
```

> Only inspect non-sensitive columns of `api_credential` (e.g. `id, provider_name, endpoint_url, is_active, created_at, updated_at`); never `SELECT api_key, api_secret`.

### 3.4 Common MySQL Issues

| Symptom | Investigation | Suggested action |
|---------|---------------|------------------|
| Task stays `SENDING` and logs show `Task stuck, re-enqueue pending details: id=..., pendingCount=...` | Run SQL 1/2 above; correlate with `SmsConsumer` and RabbitMQ queues | Note: `TaskScanScheduler.recoverStaleSendingTasks()` calls `messageProducer.enqueueTask(taskId)`, but `enqueueTask` only enqueues tasks in `PENDING` status; for `SENDING` tasks it logs `is not in PENDING status, skip enqueue` and returns (current code behavior). So the recovery scheduler alone may not re-enqueue a stuck `SENDING` task; manually inspect that task's details and `sms.queue`/`sms.dlq` before deciding, and do not overwrite status to hide the issue |
| All details of a `SENDING` task are processed but status stays `SENDING` | When `pendingCount == 0` the scheduler (30s period) marks it `COMPLETED`; check whether the app is running and logs are normal | Wait one scheduler cycle and re-check; recover the app first if it is down |
| Scheduled task not triggered | SQL 3; verify `scheduled_at` value/timezone and `updated_at`; scheduler uses `@Scheduled(fixedRate = 5000)` | Check app clock and `serverTimezone=Asia/Shanghai`; confirm task status is still `PENDING` (`CANCELLED` tasks never trigger) |
| Cancel returns `任务发送中，无法取消` / `任务已完成，无法取消` / `任务已取消` | `TaskService.cancelTask` explicitly rejects `SENDING` / `COMPLETED` / `CANCELLED` (behavior after Bug #3 fix in `TEST-REPORT.md`) | Expected validation, not a fault; only `PENDING` tasks can be cancelled, and cancellation batch-marks `PENDING` details as `SKIPPED` |
| Chinese garbled text (seed data, `blacklist.reason`, etc.) | `SHOW VARIABLES LIKE 'character_set%';` and `HEX(name)` from SQL 8 | Confirm `init.sql` contains `SET NAMES utf8mb4;` and the volume was empty at initialization; already-corrupted rows cannot be fixed by restart and require re-initialization assessment (**destructive, be careful**, see 4.4) |
| App reports DB connection timeout / pool exhaustion | `SHOW PROCESSLIST;` for long-running transactions/lock waits; Hikari `maximum-pool-size: 20` | Locate slow queries or long transactions first (e.g. `createTask` saves details one by one and enqueues in a transaction for large tasks); read-only diagnosis first, consider terminating sessions only as a deliberate write/ops action |
| Changes to `sql/init.sql` do not take effect | The `mysql-data` volume already exists, so entrypoint init scripts do not re-run | Recreate the volume per 4.4 only when data loss is acceptable; otherwise evaluate through the normal migration/application process |
| Details deleted by FK cascade | `fk_detail_task ... ON DELETE CASCADE`: deleting an `sms_task` row cascades to its `sms_detail` rows | Do not casually delete `sms_task` rows; read-only queries are sufficient for troubleshooting |

---

## 4. Docker Compose Startup & Health Check Triage

### 4.1 Service Topology (from `docker-compose.yml`)

| Service | Container name | Image | Ports | Health check | Notes |
|---------|----------------|-------|-------|--------------|-------|
| `mysql` | `asynsms-mysql` | `mysql:8.0` | `3306:3306` | `mysqladmin ping -h localhost -u root ...`, 10s interval / 5s timeout / 10 retries | Volume `mysql-data:/var/lib/mysql`; `./sql/init.sql:/docker-entrypoint-initdb.d/init.sql` |
| `redis` | `asynsms-redis` | `redis:7-alpine` | `6379:6379` | `redis-cli ping`, 10s / 3s / 10 | — |
| `rabbitmq` | `asynsms-rabbitmq` | `rabbitmq:4.0-management-alpine` | `5672:5672` (AMQP), `15672:15672` (Management UI) | `rabbitmq-diagnostics check_port_connectivity`, 15s / 10s / 10 | — |
| `app` | `asynsms-app` | Built locally from `Dockerfile` (multi-stage: `maven:3.9-eclipse-temurin-21-alpine` → `eclipse-temurin:21-jre-alpine`) | `8080:8080` | No container healthcheck; verify via `/actuator/health` | Environment `SPRING_PROFILES_ACTIVE=docker`; `depends_on` waits for all three dependencies with `condition: service_healthy` |

Network: `asynsms-net` (bridge). Docker profile config in `application-docker.yml`: MySQL host `mysql`, Redis host `redis`, RabbitMQ host `rabbitmq`.

### 4.2 Startup & Health Verification (read-only / non-destructive)

```bash
# Status and health of all services
docker compose ps

# Dependency health status
docker inspect --format '{{.Name}} => {{.State.Health.Status}}' asynsms-mysql asynsms-redis asynsms-rabbitmq

# Service logs (to locate startup failures)
docker compose logs --tail=200 mysql
docker compose logs --tail=200 redis
docker compose logs --tail=200 rabbitmq
docker compose logs --tail=200 app

# Application health endpoint (normally {"status":"UP"})
curl -s http://localhost:8080/actuator/health

# Main page reachability
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/

# Port occupancy check (Windows PowerShell example)
Get-NetTCPConnection -LocalPort 8080,3306,6379,5672,15672 -ErrorAction SilentlyContinue |
  Select-Object LocalPort, State, OwningProcess
```

### 4.3 Common Startup Issues

| Symptom | Key checks | Suggested action |
|---------|------------|------------------|
| `app` restarts or fails to start after `docker compose up -d` | `depends_on` requires mysql/redis/rabbitmq to all be `service_healthy`; check `docker compose ps` first | Fix why dependencies are unhealthy (logs, ports, volume permissions), then observe `app`; do not bypass health dependencies with forced `--no-deps` |
| `app` cannot connect to `mysql`/`redis`/`rabbitmq` | Is `SPRING_PROFILES_ACTIVE=docker` active so `application-docker.yml` is used? Running `mvn spring-boot:run` on the host uses default `application.yml` and connects to `localhost` | Keep the docker profile inside containers; for local runs verify local middleware port mappings |
| Changes to `application.yml` / `application-docker.yml` do not take effect | Config is baked into the image; `restart` alone does not rebuild it | Per README: `docker compose up -d --build app` to rebuild and start |
| Port binding failure (`address already in use`) on `docker compose up -d` | 8080/3306/6379/5672/15672 occupied by other host processes | Stop the conflicting process or remap host ports; confirm the owner with the port check command above |
| MySQL health check stays `starting` / `unhealthy` | `docker compose logs mysql` for initialization failures (first init runs `init.sql`), volume corruption, disk space | Do not delete the `mysql-data` volume blindly; back up and confirm root cause first. On a slow first init, wait within the retry window before intervening |
| RabbitMQ Management UI unreachable (15672) | Is the container healthy, is the port mapped, try `http://localhost:15672` | Check `docker compose logs rabbitmq` and `docker compose ps`; management account is in `docker-compose.yml` |
| RabbitMQ startup conflicts around queues/users | Were compose default user/password env vars changed while reusing old data (if persisted)? | Verify compose config and container logs; note this repo's compose has no persistent volume for RabbitMQ, so restarting the container loses queue metadata (evaluate persistence for production) |
| After `app` starts, `/actuator/health` is not UP or returns 404 | Only `health,info` are exposed; 404 means routing/app is not up; for 500/DOWN check app logs for dependency health indicators | Identify the failing dependency (DB/Redis/RabbitMQ) from logs and fix it first |
| Frontend loads (200) but APIs fail | For 4xx/5xx on `/api/...`, check app logs and `GlobalExceptionHandler` output | Validation errors return 400 with field messages; unexpected exceptions return 500 `服务器内部错误` — use the stack trace to localize |
| Historical issues from `TEST-REPORT.md` reappear (stuck SENDING / silent cancel / garbled seed data) | The report records Bugs #1–#3 as fixed and regression-tested; if still seen, cross-check Sections 1 and 3 | Verify read-only per the relevant section; do not roll back or directly modify the DB |

### 4.4 Stop, Cleanup & Data Risk Warnings

```bash
docker compose down        # stop and remove containers/network, keep mysql-data volume
docker compose down -v     # also remove mysql-data volume: all data and initialization results are lost
```

> ⚠️ **Destructive operation warning**: `docker compose down -v`, deleting volumes, deleting RabbitMQ queues (`sms.queue` / `sms.dlq`), purging queues, bulk-updating `sms_detail` statuses, and `DELETE FROM sms_task` (cascades to `sms_detail`) are irreversible or business-impacting. Back up, confirm the blast radius, and get approval before executing; this runbook defaults to read-only diagnostics.

---

## 5. Read-Only Diagnostic Command Cheat Sheet

```bash
# Container status + health
docker compose ps
curl -s http://localhost:8080/actuator/health

# RabbitMQ: backlog and consumers
docker compose exec rabbitmq rabbitmqctl list_queues -p / name messages messages_ready messages_unacknowledged consumers
docker compose exec rabbitmq rabbitmqctl list_bindings -p / source_name destination_name routing_key

# Redis: rate-limit bucket state
docker compose exec redis redis-cli PING
docker compose exec redis redis-cli HGETALL sms:rate-limit:bucket
docker compose exec redis redis-cli TTL sms:rate-limit:bucket

# MySQL: task and detail overview (after entering the mysql client)
# SELECT id, status, total_count, success_count, fail_count FROM sms_task ORDER BY id DESC LIMIT 10;
# SELECT task_id, status, COUNT(*) FROM sms_detail GROUP BY task_id, status ORDER BY task_id DESC LIMIT 30;

# Application log keywords
docker compose logs --tail=500 app | Select-String -Pattern "Rate limit|Max retry|Detail not found|Task stuck|is not in PENDING|ERROR|WARN"
```

> Note: all commands and fields above are taken directly from this repository's code, configuration, `sql/init.sql`, and `docker-compose.yml`. Any table name, queue name, Redis key, or endpoint not listed here does not exist in this project — do not invent them during troubleshooting.
