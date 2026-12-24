# AsynSMS 后端运维与排障手册

> 适用范围：本仓库当前代码（Spring Boot 3.5.14 / Java 21 / MySQL 8.0 / Redis 7 / RabbitMQ 4.0 / Docker Compose）。  
> 排障原则：**先只读观测，再定位，最后才考虑变更**。本文所有命令均可只读执行；涉及删数据、删队列、清卷的操作均已标注风险，未经确认不要执行。  
> 语言版本：[中文](troubleshooting.md) | [English](troubleshooting.en.md) | [日本語](troubleshooting.ja.md)

## 目录

- [0. 快速定位路径](#0-快速定位路径)
- [1. RabbitMQ DLX / DLQ 堆积与死信排查](#1-rabbitmq-dlx--dlq-堆积与死信排查)
- [2. Redis Lua 限流器与连接故障](#2-redis-lua-限流器与连接故障)
- [3. MySQL 表结构、查询与诊断](#3-mysql-表结构查询与诊断)
- [4. Docker Compose 启动与健康检查排障](#4-docker-compose-启动与健康检查排障)
- [5. 常用只读诊断命令速查](#5-常用只读诊断命令速查)

---

## 0. 快速定位路径

1. **看容器状态与健康**：`docker compose ps`，确认 `asynsms-mysql`、`asynsms-redis`、`asynsms-rabbitmq`、`asynsms-app` 四个容器均为 `healthy` / `Up`。
2. **看应用健康端点**：`curl http://localhost:8080/actuator/health`，正常返回 `{"status":"UP"}`（`management.endpoints.web.exposure.include` 仅暴露 `health,info`）。
3. **看应用日志**：`docker compose logs --tail=200 app`，按关键字定位：
   - `Rate limit acquire timeout after ...ms` / `Rate limit timeout, requeue detailId=...` → 见第 2 节
   - `Detail not found (tx not committed?), requeue` → 见第 1 节
   - `Max retry reached` / `超过最大重试次数` → 见第 1 节
   - `Task stuck, re-enqueue pending details` / `is not in PENDING status, skip enqueue` → 见第 1、3 节
4. **看中间件 backlog**：RabbitMQ 管理界面 `http://localhost:15672`（账号见 `docker-compose.yml`）查看 `sms.queue` 与 `sms.dlq`；Redis 查 `sms:rate-limit:bucket`；MySQL 查 `sms_task` / `sms_detail`。

---

## 1. RabbitMQ DLX / DLQ 堆积与死信排查

### 1.1 实际拓扑（来自 `RabbitMQConfig.java`）

| 对象 | 名称 | 说明 |
|------|------|------|
| 主交换机 | `sms.exchange` | DirectExchange |
| 主队列 | `sms.queue` | durable；队列参数 `x-dead-letter-exchange=sms.dlx.exchange`、`x-dead-letter-routing-key=sms.dlq` |
| 主绑定 | `sms.exchange` --(`sms.send`)--> `sms.queue` | 生产者使用的 routing key |
| 死信交换机 | `sms.dlx.exchange` | DirectExchange |
| 死信队列 | `sms.dlq` | durable；绑定 routing key `sms.dlq` |

相关 Spring AMQP 配置（`application.yml`）：`publisher-confirm-type: correlated`、`publisher-returns: true`、`template.mandatory: true`、`listener.simple.acknowledge-mode: manual`、`prefetch: 1`、`retry.enabled: false`、`default-requeue-rejected: false`。

消息体 `SmsMessage` 字段：`detailId`、`taskId`、`phone`、`content`、`retryCount`。

### 1.2 消费与死信路径（来自 `SmsConsumer.java`、`MessageProducer.java`）

| 场景 | 代码行为 | 队列结果 |
|------|----------|----------|
| `sms_detail` 查不到（生产者事务尚未提交） | 日志 `Detail not found (tx not committed?), requeue`，`Thread.sleep(200)` 后 `basicNack(requeue=true)` | 返回 `sms.queue` 重投 |
| 明细已是 `SUCCESS` 或 `FAIL` | 幂等跳过，`basicAck` | 从 `sms.queue` 移除，不重复发送 |
| `smsSender.send` 失败（返回 `success=false`） | `markDetailRetry`（`retry_count+1`、记录 `fail_reason`）→ `retrySend`（`retryCount+1` 后重新发布到 `sms.exchange` / `sms.send`）→ `basicAck` 原消息 | 新消息进入 `sms.queue`，**不进入 DLQ** |
| 发送抛异常 | `markDetailRetry("发送异常: ...")` → `retrySend` → `basicAck` | 同上，新消息进入 `sms.queue` |
| 消息自带 `retryCount >= sms.max-retry`（默认 3） | `markDetailFail(..., "超过最大重试次数(3)", retryCount)` → `basicNack(requeue=false)` | 经 `sms.dlx.exchange` 路由到 `sms.dlq` |
| 令牌桶 5 秒内未取到令牌 | `log.warn("Rate limit timeout, requeue detailId=...")` → `basicNack(requeue=true)` | 返回 `sms.queue` 重投，**不进入 DLQ**（见第 2 节） |

> 关键事实：**只有 `retryCount >= max-retry` 的 `basicNack(requeue=false)` 才会进入 `sms.dlq`**。限流超时走的是 `requeue=true`，表现是 `sms.queue` 反复投递，而不是 DLQ 增长。  
> 另外：代码中没有 `sms.dlq` 的监听器，也没有死信自动重放接口；DLQ 中消息会持续堆积，需人工按流程处理。

### 1.3 只读观测命令

```bash
# 队列堆积、未确认数、消费者数（在容器内执行 rabbitmqctl）
docker compose exec rabbitmq rabbitmqctl list_queues -p / name messages messages_ready messages_unacknowledged consumers

# 查看队列参数，确认 DLX 配置存在
docker compose exec rabbitmq rabbitmqctl list_queues -p / name arguments

# 查看交换机与绑定
docker compose exec rabbitmq rabbitmqctl list_exchanges -p / name type durable
docker compose exec rabbitmq rabbitmqctl list_bindings -p / source_name destination_name routing_key

# 查看被拒绝/死信统计（若启用）
docker compose exec rabbitmq rabbitmqctl list_queues -p / name message_stats.publish message_stats.deliver_get message_stats.redeliver
```

RabbitMQ 管理 HTTP API（只读；账号与密码为 `docker-compose.yml` 中的 RabbitMQ 账号，用 `-u` 交互输入密码，避免把密码写进 shell 历史）：

```bash
# 查看队列详情（含 arguments、messages、messages_unacknowledged）
curl -u asynsms http://localhost:15672/api/queues/%2F/sms.queue
curl -u asynsms http://localhost:15672/api/queues/%2F/sms.dlq

# 非破坏性“查看”消息：ackmode=ack_requeue_true 会把消息放回队列，不会消费掉
curl -u asynsms -X POST http://localhost:15672/api/queues/%2F/sms.dlq/get \
  -H "content-type: application/json" \
  -d '{"count":5,"ackmode":"ack_requeue_true","encoding":"auto"}'
```

管理界面操作注意：在 `sms.dlq` 页面使用 **Get messages** 时，选择 `Nack message requeue true`（或 `Ack message requeue true` 视版本而定）的方式预览，不要选 `Ack` / `Nack requeue false`，否则会真正删除消息。

### 1.4 排查决策表

| 现象 | 优先检查 | 处理建议（非破坏性优先） |
|------|----------|--------------------------|
| `sms.queue` ready 持续增长，`consumers` 为 0 | App 是否启动成功、是否连上 RabbitMQ（`docker compose logs app`） | 先恢复 App / 网络，不要清队列 |
| `sms.queue` `unacknowledged` 长期 > 0 | 消费者是否卡在限流、SMS 发送延迟或 Redis/DB 异常；`prefetch=1` 时每个消费者最多 1 条未确认 | 按第 2、3 节先解决下游阻塞；必要时重启 app 容器让未确认消息重新入队 |
| `sms.queue` 反复 redeliver，无 DLQ 增长 | 日志中是否有 `Detail not found`（事务时序）或 `Rate limit timeout`（限流超时） | 前者短暂重试可自愈，持续出现要查数据库连接/事务；后者调整限流速率（第 2 节） |
| `sms.dlq` 增长 | 日志 `Max retry reached`、`sms_detail.status='FAIL'` 且 `fail_reason='超过最大重试次数(3)'` | 先在 MySQL 核对明细状态，再决定是否人工重放；**不要直接删队列或清空 DLQ** |
| 启动时队列声明报 `PRECONDITION_FAILED` | 持久化卷里已有同名队列但参数不同（例如缺少 `x-dead-letter-exchange`） | 确认队列参数后，评估停服/重建队列的影响再处理；不要在运行中随意删队列 |
| 发布端日志 `[CONFIRM FAIL]` 或 `[RETURN]` | `sms.exchange`、绑定 `sms.send` → `sms.queue` 是否被改动；mandatory 路由失败会触发 Returns | 恢复交换机/绑定拓扑（由应用启动自动声明），不要手改队列名 |

### 1.5 死信（DLQ）人工重放注意事项

由于仓库**未提供重放 API**，如需重放必须人工操作，且注意幂等保护：

1. 先从 MySQL 确认 `sms_detail.status`。若目标明细已是 `FAIL`，`SmsConsumer` 会因幂等保护直接 `basicAck` 跳过（同时 `retryCount >= max-retry` 的消息还会再次被 `basicNack` 回 DLQ），**单纯把 DLQ 消息重新发回 `sms.exchange` / `sms.send` 不会重新发送短信**。
2. 若要真正重试，需要业务评估后把对应 `sms_detail` 的 `status` 置回 `PENDING`、`retry_count` 重置为 0（属于**写操作**，先备份/确认影响范围），再以正确 JSON（`detailId`、`taskId`、`phone`、`content`、`retryCount`）重新发布到 `sms.exchange` / `sms.send`，或使用 RabbitMQ Shovel / 管理界面手动重发。
3. 修复根因（网关、模板、号码）前不要批量重放，避免再次打满 DLQ。

---

## 2. Redis Lua 限流器与连接故障

### 2.1 实现要点（来自 `RateLimiter.java`、`RedisConfig.java`、`application.yml`）

- Redis Key：`sms:rate-limit:bucket`（Hash，字段 `tokens`、`last_refill`；每次执行脚本后 `EXPIRE key 60`，空闲 60 秒后自动过期，下次调用按满桶重建）。
- 桶容量：代码常量 `CAPACITY = 20`（约 2 秒令牌，允许短时突发）。
- 速率：配置 `sms.rate-limit.permits-per-second`，`application.yml` 与 `application-docker.yml` 默认 10（条/秒；`application-docker.yml` 未覆盖该项时沿用 `application.yml` 的值）。
- 脚本：`HMGET` 读取 → 按 `elapsed * rate / 1000` 补充（上限 capacity）→ 足够则扣减并返回 1 → `HMSET` 写回 → `EXPIRE 60`，由 Redis 原子执行。
- 消费端调用：`SmsConsumer` 中 `rateLimiter.acquire(5000)`；内部 `tryAcquire()` 失败后 `Thread.sleep(50)` 循环直到超时，超时日志 `Rate limit acquire timeout after 5000ms`；随后消费者日志 `Rate limit timeout, requeue detailId=...` 并 `basicNack(requeue=true)`。
- 时间来源：脚本里的 `now` 是应用侧 `System.currentTimeMillis()` 传入的（ARGV[3]），`elapsed = max(0, now - last_refill)`。
- 连接配置：`spring.data.redis.host`（本地默认 `localhost`，docker profile 为 `redis`）、`port: 6379`、`timeout: 3000ms`、Lettuce 连接池 `max-active: 16`、`max-idle: 8`、`min-idle: 2`。序列化器均为 `StringRedisSerializer`。

### 2.2 只读观测命令

```bash
# 连通性（与 docker-compose healthcheck 相同）
docker compose exec redis redis-cli ping

# 查看令牌桶状态：key 不存在属正常（尚未请求或已过 60 秒 TTL）
docker compose exec redis redis-cli TYPE sms:rate-limit:bucket
docker compose exec redis redis-cli HGETALL sms:rate-limit:bucket
docker compose exec redis redis-cli TTL sms:rate-limit:bucket

# Redis 基础状态
docker compose exec redis redis-cli INFO clients
docker compose exec redis redis-cli INFO stats
docker compose exec redis redis-cli SLOWLOG GET 10
```

`HGETALL` 预期字段：`tokens`（当前剩余令牌，数值型字符串）、`last_refill`（上次刷新时的毫秒时间戳字符串）。

### 2.3 常见故障与处理

| 现象 / 日志 | 根因判断 | 处理建议 |
|-------------|----------|----------|
| 大量 `Rate limit acquire timeout after 5000ms` + `Rate limit timeout, requeue detailId=...`；`sms.queue` ready/redeliver 高，`sms.dlq` 不增长 | 入队速度超过 `permits-per-second`（默认 10/s），或桶被多实例共享打满 | 确认业务峰值吞吐；通过 `sms.rate-limit.permits-per-second` 调整（修改 `application.yml` / `application-docker.yml` 后需重建/重启 App：`docker compose up -d --build app`）。观察 `sms.queue` 消费速率与 `messages_unacknowledged`，不要清 Redis key 来“提速” |
| 多个 App 实例时令牌补充异常、`HGETALL` 中 `last_refill` 长期不前进 | 脚本使用应用侧 `System.currentTimeMillis()`；实例间时钟不同步会导致 `elapsed` 计算偏小（甚至为 0，被 `math.max(0, ...)` 截断） | 同步各宿主机 NTP/时钟；确认后再观察 `tokens`/`last_refill` 变化 |
| 日志出现 `RedisConnectionFailureException` / `Unable to connect to Redis`，或启动阶段报 Lettuce 连接失败 | Redis 容器未 healthy、端口/网络不对、profile 错用（宿主机本地运行未用 docker profile 时连 `localhost:6379`；容器内必须 `SPRING_PROFILES_ACTIVE=docker` 才连 `redis:6379`） | 先 `docker compose ps`、`docker compose logs redis`，确认 `asynsms-redis` healthy、端口 6379 未被占用、App 使用 docker profile。Redis 不可用时 `SmsConsumer` 在 `rateLimiter.acquire` 处抛异常，消息不会被 ACK，恢复 Redis 后需关注 `sms.queue` 未确认数与重复投递，不要直接伸手删队列 |
| `sms:rate-limit:bucket` 不存在 / `TTL` 为 60 附近 | 正常：首次请求才懒创建，且每次脚本后重置 TTL = 60 秒 | 无需处理；不要手工写入 `tokens` 字段 |
| Redis 内存/连接数异常 | 连接池配置固定为 `max-active: 16`、`max-idle: 8`、`min-idle: 2`；检查 `INFO clients` 是否打满、是否有连接泄漏怀疑点（如外部工具） | 以日志与 `INFO` 为准，调整连接池需改配置并重建/重启 App |
| 限流行为“过于严格/宽松” | 桶容量固定为 20，与 `permits-per-second` 无关；短时突发最多消耗 20 个令牌 | 结合业务评估 `permits-per-second`；该行为属于设计而非故障 |

> 提醒：限流超时使用 `basicNack(requeue=true)`，若长期超时会造成消息在 `sms.queue` 内热循环重投并占用 `prefetch=1` 的消费位，优先通过限流速率或下游问题解决，不要用删除 Redis key 的方式规避。

---

## 3. MySQL 表结构、查询与诊断

### 3.1 真实表结构与索引（来自 `sql/init.sql` 与 JPA 实体）

数据库名：`asynsms`（`docker-compose.yml` 中 `MYSQL_DATABASE`，`application*.yml` 连接串同为 `asynsms`）。表均使用 `InnoDB`、`utf8mb4`。Hibernate 配置 `ddl-auto: update`，启动时可能自动调整表结构；`application.yml` 中 `show-sql: false`、`open-in-view: false`，Hikari 连接池 `minimum-idle: 5`、`maximum-pool-size: 20`。

| 表名 | 主要列（准确名称） | 约束/索引 |
|------|--------------------|-----------|
| `sms_task` | `id`, `task_name`, `template_content`, `total_count`, `success_count`, `fail_count`, `status`, `scheduled_at`, `created_at`, `updated_at` | 主键 `id`；`status` 取值 `PENDING` / `SENDING` / `COMPLETED` / `CANCELLED`；索引 `idx_status(status)`、`idx_created_at(created_at)` |
| `sms_detail` | `id`, `task_id`, `phone`, `content`, `status`, `retry_count`, `fail_reason`, `sent_at`, `created_at` | 主键 `id`；`status` 取值 `PENDING` / `SUCCESS` / `FAIL` / `SKIPPED`；索引 `idx_task_id(task_id)`、`idx_status(status)`、`idx_phone(phone)`；外键 `fk_detail_task(task_id)` → `sms_task(id)` `ON DELETE CASCADE` |
| `virtual_user` | `id`, `name`, `phone`, `email`, `created_at` | 唯一索引 `uq_phone(phone)`；种子数据 10 条 |
| `blacklist` | `id`, `phone`, `reason`, `created_at` | 唯一索引 `uq_phone(phone)`；种子数据 1 条（`13800010099`） |
| `unsubscribe` | `id`, `phone`, `reason`, `created_at` | 唯一索引 `uq_phone(phone)` |
| `api_credential` | `id`, `provider_name`, `api_key`, `api_secret`, `endpoint_url`, `is_active`, `created_at`, `updated_at` | `api_key` / `api_secret` 为加密后存储；**排障时不要查询或导出这两列** |

补充事实：
- `sql/init.sql` 首行已包含 `SET NAMES utf8mb4;`（`TEST-REPORT.md` 记录的 Bug #1 修复），避免 MySQL 容器初始化种子数据时中文双重编码乱码。
- `sql/init.sql` 挂载到 MySQL 容器的 `/docker-entrypoint-initdb.d/init.sql`，**仅在数据卷 `mysql-data` 为空时首次初始化执行**；已有数据卷时修改 `init.sql` 不会自动生效。
- 任务进度 `progressPercent = (success_count + fail_count) * 100 / total_count`（`TaskResponse.from`），`SKIPPED` 明细不计入分子，因此含跳过号码的任务完成后进度可能低于 100%，属现有实现行为。

### 3.2 连接与状态只读检查

```bash
# 容器与健康状态（Healthcheck 为 mysqladmin ping）
docker compose ps mysql
docker inspect --format '{{.State.Health.Status}}' asynsms-mysql

# 进入 MySQL 客户端（-p 交互输入密码，不在命令行写明文密码）
docker compose exec mysql mysql -u asynsms -p asynsms

# 在 mysql> 中执行：
SHOW DATABASES;
SHOW TABLES;
SHOW CREATE TABLE sms_detail;
SHOW INDEX FROM sms_detail;
SHOW VARIABLES LIKE 'character_set%';
SHOW PROCESSLIST;
```

### 3.3 常用只读诊断 SQL

```sql
-- 1) 卡在 SENDING 的任务（配合 TaskScanScheduler 每 30 秒兜底逻辑排查）
SELECT id, task_name, total_count, success_count, fail_count, status,
       scheduled_at, created_at, updated_at
FROM sms_task
WHERE status = 'SENDING'
ORDER BY updated_at ASC;

-- 2) 卡住任务中仍未处理的明细（updated_at 早于 2 分钟前需重点看）
SELECT task_id, status, COUNT(*) AS cnt
FROM sms_detail
WHERE task_id IN (SELECT id FROM sms_task WHERE status = 'SENDING')
GROUP BY task_id, status;

-- 3) 已到时间但还未被定时调度入队的 PENDING 任务（调度器每 5 秒扫描一次）
SELECT id, task_name, scheduled_at, created_at
FROM sms_task
WHERE status = 'PENDING'
  AND scheduled_at IS NOT NULL
  AND scheduled_at <= NOW()
ORDER BY scheduled_at ASC;

-- 4) 失败明细与重试情况（DLQ 对应关系核对）
SELECT id, task_id, phone, status, retry_count, fail_reason, sent_at
FROM sms_detail
WHERE status = 'FAIL'
ORDER BY retry_count DESC, id DESC
LIMIT 50;

-- 5) 重试次数分布与失败原因聚合
SELECT retry_count, fail_reason, COUNT(*) AS cnt
FROM sms_detail
WHERE status = 'FAIL'
GROUP BY retry_count, fail_reason
ORDER BY cnt DESC;

-- 6) 任务维度进度与跳过数量核对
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

-- 7) 黑名单/退订过滤核对
SELECT id, phone, reason, created_at FROM blacklist ORDER BY id DESC LIMIT 20;
SELECT id, phone, reason, created_at FROM unsubscribe ORDER BY id DESC LIMIT 20;

-- 8) 种子数据与编码抽查（出现乱码时检查 HEX 与连接字符集）
SELECT id, name, phone, HEX(name) AS name_hex FROM virtual_user ORDER BY id;
```

> 查询 `api_credential` 时只允许检查非敏感列（如 `id, provider_name, endpoint_url, is_active, created_at, updated_at`），不要 `SELECT api_key, api_secret`。

### 3.4 常见 MySQL 问题

| 现象 | 排查 | 处理建议 |
|------|------|----------|
| 任务长时间 `SENDING` 且日志出现 `Task stuck, re-enqueue pending details: id=..., pendingCount=...` | 查看上面 SQL 1/2；结合 `SmsConsumer` 与 RabbitMQ 队列 | 注意：`TaskScanScheduler.recoverStaleSendingTasks()` 调用 `messageProducer.enqueueTask(taskId)`，而 `enqueueTask` 仅在任务状态为 `PENDING` 时入队，对 `SENDING` 任务会记录 `is not in PENDING status, skip enqueue` 并返回（当前代码事实）。因此仅靠兜底调度可能无法把滞留 `SENDING` 任务重新入队，需要人工核对该任务的明细与 `sms.queue`/`sms.dlq` 后决定处理方式，不要直接改状态掩盖问题 |
| `SENDING` 任务明细全部处理完但状态未变 `COMPLETED` | `pendingCount == 0` 时调度器（30 秒周期）会置为 `COMPLETED`；确认 App 是否在运行、日志是否正常 | 等待一个调度周期并复查；若 App 未运行先恢复 App |
| 定时任务未触发 | SQL 3；确认 `scheduled_at` 时区/值与 `updated_at`；调度器 `@Scheduled(fixedRate = 5000)` | 检查 App 时钟与 `serverTimezone=Asia/Shanghai` 配置；确认任务状态仍为 `PENDING`（已 `CANCELLED` 的不再触发） |
| 取消任务报错 `任务发送中，无法取消` / `任务已完成，无法取消` / `任务已取消` | `TaskService.cancelTask` 对 `SENDING` / `COMPLETED` / `CANCELLED` 明确拒绝（`TEST-REPORT.md` Bug #3 修复后行为） | 属预期校验，不是故障；仅 `PENDING` 任务可取消，取消时 `PENDING` 明细被批量置为 `SKIPPED` |
| 中文乱码（种子数据、`blacklist.reason` 等） | `SHOW VARIABLES LIKE 'character_set%';` 与 SQL 8 的 `HEX(name)` | 确认 `init.sql` 已含 `SET NAMES utf8mb4;` 且初始化时数据卷为空；已写入的错误编码数据无法靠重启修复，需评估重新初始化（**破坏性，慎用**，见 4.4） |
| 应用报数据库连接超时 / 连接池耗尽 | `SHOW PROCESSLIST;` 查看长时间运行的事务/锁等待；确认 Hikari `maximum-pool-size: 20` | 先定位慢查询或长事务（如大批量创建任务时 `createTask` 事务逐条保存明细并入队）；只读诊断，必要时才考虑终止会话（写/运维操作，需谨慎） |
| `sql/init.sql` 修改后未生效 | 数据卷 `mysql-data` 已存在，entrypoint 初始化脚本不会再次执行 | 仅在确认可丢弃数据时按 4.4 重建卷；正常变更优先通过应用/迁移流程评估 |
| 外键级联导致明细被删 | `fk_detail_task ... ON DELETE CASCADE`：删除 `sms_task` 记录会级联删除对应 `sms_detail` | 不要随意删除 `sms_task` 行；排障只读查询即可 |

---

## 4. Docker Compose 启动与健康检查排障

### 4.1 服务拓扑（来自 `docker-compose.yml`）

| 服务 | 容器名 | 镜像 | 端口 | 健康检查 | 备注 |
|------|--------|------|------|----------|------|
| `mysql` | `asynsms-mysql` | `mysql:8.0` | `3306:3306` | `mysqladmin ping -h localhost -u root ...`，10s 间隔 / 5s 超时 / 10 次重试 | 卷 `mysql-data:/var/lib/mysql`；`./sql/init.sql:/docker-entrypoint-initdb.d/init.sql` |
| `redis` | `asynsms-redis` | `redis:7-alpine` | `6379:6379` | `redis-cli ping`，10s / 3s / 10 次 | — |
| `rabbitmq` | `asynsms-rabbitmq` | `rabbitmq:4.0-management-alpine` | `5672:5672`（AMQP）、`15672:15672`（管理 UI） | `rabbitmq-diagnostics check_port_connectivity`，15s / 10s / 10 次 | — |
| `app` | `asynsms-app` | 本地 `Dockerfile` 构建（多阶段：`maven:3.9-eclipse-temurin-21-alpine` → `eclipse-temurin:21-jre-alpine`） | `8080:8080` | 无容器 healthcheck，使用 `/actuator/health` 验证 | 环境变量 `SPRING_PROFILES_ACTIVE=docker`；`depends_on` 三个依赖均为 `condition: service_healthy` |

网络：`asynsms-net`（bridge）。docker profile 配置在 `application-docker.yml`：MySQL 主机 `mysql`、Redis 主机 `redis`、RabbitMQ 主机 `rabbitmq`。

### 4.2 启动与健康验证（只读 / 非破坏性）

```bash
# 查看所有服务状态与健康
docker compose ps

# 查看依赖健康状态
docker inspect --format '{{.Name}} => {{.State.Health.Status}}' asynsms-mysql asynsms-redis asynsms-rabbitmq

# 查看各服务日志（定位启动失败原因）
docker compose logs --tail=200 mysql
docker compose logs --tail=200 redis
docker compose logs --tail=200 rabbitmq
docker compose logs --tail=200 app

# 应用健康端点（正常为 {"status":"UP"}）
curl -s http://localhost:8080/actuator/health

# 主页面可达性
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/

# 端口占用检查（Windows PowerShell 示例）
Get-NetTCPConnection -LocalPort 8080,3306,6379,5672,15672 -ErrorAction SilentlyContinue |
  Select-Object LocalPort, State, OwningProcess
```

### 4.3 常见启动问题

| 现象 | 排查要点 | 处理建议 |
|------|----------|----------|
| `docker compose up -d` 后 `app` 反复重启或未启动 | `depends_on` 要求 mysql/redis/rabbitmq 全部 `service_healthy`；先看 `docker compose ps` 中三者是否 healthy | 先解决依赖容器不健康原因（日志、端口、卷权限），再观察 app；不要用强制 `--no-deps` 绕过健康依赖 |
| `app` 报连不上 `mysql`/`redis`/`rabbitmq` | 是否通过 `SPRING_PROFILES_ACTIVE=docker` 使用 `application-docker.yml`；若在宿主机直接 `mvn spring-boot:run` 走默认 `application.yml` 则连 `localhost` | 容器内保持 docker profile；本地运行确认本地中间件端口映射正常 |
| 修改 `application.yml` / `application-docker.yml` 后配置未生效 | 配置被打包进镜像；仅 `restart` 不会重新构建镜像 | 按 README：`docker compose up -d --build app` 重建并启动 |
| `docker compose up -d` 端口绑定失败（address already in use） | 8080/3306/6379/5672/15672 被本机其他进程占用 | 停掉冲突进程或调整本机端口映射；排查前用上面的端口检查命令确认占用者 |
| MySQL 健康检查一直 `starting` / `unhealthy` | `docker compose logs mysql` 看初始化是否失败（首次初始化执行 `init.sql`）、数据卷是否损坏、磁盘空间 | 不要直接删 `mysql-data` 卷；先备份/确认原因。仅首次初始化慢时可等待重试次数用尽前恢复 |
| RabbitMQ 管理 UI 打不开（15672） | 容器是否 healthy、端口是否映射、浏览器访问 `http://localhost:15672` | 先 `docker compose logs rabbitmq` 与 `docker compose ps`；管理账号见 `docker-compose.yml` |
| RabbitMQ 启动时报队列/用户相关冲突 | 是否改过 compose 中的默认用户/密码环境变量但复用了旧数据（若有持久化） | 核对 compose 配置与容器日志；注意本仓库 compose 未为 RabbitMQ 配置持久化卷，重启容器会丢失队列元数据（生产部署需自行评估持久化） |
| `app` 启动后 `/actuator/health` 非 UP 或 404 | 仅暴露了 `health,info`；404 说明路由/应用未起来；500/DOWN 看 app 日志中依赖健康指示器 | 按日志定位具体依赖（DB/Redis/RabbitMQ），先修依赖 |
| 前端页面 200 但接口异常 | 浏览器/接口调用 `/api/...` 返回 4xx/5xx 时看 app 日志与 `GlobalExceptionHandler` 输出 | 参数校验错误为 400 并返回字段信息；未预期异常为 500 `服务器内部错误`，结合堆栈定位 |
| `TEST-REPORT.md` 中的历史问题复现（SENDING 卡住 / Cancel 静默忽略 / 种子乱码） | 报告记录 Bug #1~#3 已修复并回归；若仍出现，对照本文第 1、3 节 | 按对应章节只读核对；不要回退或直接改库 |

### 4.4 停止、清理与数据风险提示

```bash
docker compose down        # 停止并删除容器/网络，保留 mysql-data 卷
docker compose down -v     # 同时删除 mysql-data 卷：所有数据、初始化结果全部丢失
```

> ⚠️ **破坏性操作警告**：`docker compose down -v`、删除卷、删除 RabbitMQ 队列（`sms.queue` / `sms.dlq`）、`PURGE` 队列、批量改 `sms_detail` 状态、`DELETE FROM sms_task`（会级联删 `sms_detail`）都属于不可逆或影响业务的操作。务必先备份、确认影响范围并取得授权后再执行；本手册默认只做只读诊断。

---

## 5. 常用只读诊断命令速查

```bash
# 容器状态 + 健康
docker compose ps
curl -s http://localhost:8080/actuator/health

# RabbitMQ：队列积压与消费者
docker compose exec rabbitmq rabbitmqctl list_queues -p / name messages messages_ready messages_unacknowledged consumers
docker compose exec rabbitmq rabbitmqctl list_bindings -p / source_name destination_name routing_key

# Redis：限流桶状态
docker compose exec redis redis-cli PING
docker compose exec redis redis-cli HGETALL sms:rate-limit:bucket
docker compose exec redis redis-cli TTL sms:rate-limit:bucket

# MySQL：任务与明细概况（进入 mysql 客户端后）
# SELECT id, status, total_count, success_count, fail_count FROM sms_task ORDER BY id DESC LIMIT 10;
# SELECT task_id, status, COUNT(*) FROM sms_detail GROUP BY task_id, status ORDER BY task_id DESC LIMIT 30;

# 应用日志关键字
docker compose logs --tail=500 app | Select-String -Pattern "Rate limit|Max retry|Detail not found|Task stuck|is not in PENDING|ERROR|WARN"
```

> 说明：以上命令与字段均直接取自本仓库代码、配置、`sql/init.sql` 与 `docker-compose.yml`；未列出的表名、队列名、Redis key 或接口在本项目中不存在，排障时请勿臆造。
