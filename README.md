# AsynSMS — 批量短信推送调度系统

[中文](README.md) | [English](README.en.md) | [日本語](README.ja.md)

[![Spring Boot](https://img.shields.io/badge/Spring%20Boot-3.5.14-brightgreen)](https://spring.io/projects/spring-boot)
[![Java](https://img.shields.io/badge/Java-21-orange)](https://openjdk.org/projects/jdk/21/)
[![RabbitMQ](https://img.shields.io/badge/RabbitMQ-4.0-ff69b4)](https://www.rabbitmq.com/)
[![Redis](https://img.shields.io/badge/Redis-7-red)](https://redis.io/)
[![MySQL](https://img.shields.io/badge/MySQL-8.0-blue)](https://www.mysql.com/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

**企业级批量短信推送调度系统，具备消息可靠性投递、分布式限流、死信队列、实时进度可视化等完整后端能力。**

---

## 目录

- [项目亮点](#项目亮点)
- [系统架构](#系统架构)
- [技术栈](#技术栈)
- [功能清单](#功能清单)
- [快速启动](#快速启动)
- [使用指南](#使用指南)
- [API 文档](#api-文档)
- [数据库设计](#数据库设计)
- [核心技术深入](#核心技术深入)
- [项目结构](#项目结构)
- [运维与排障](#运维与排障)

---

## 项目亮点

| 技术难点 | 实现方案 |
|----------|----------|
| **消息可靠性** | Publisher Confirm + Manual ACK + Dead Letter Queue，三重保障消息零丢失 |
| **分布式限流** | Redis + Lua 脚本实现令牌桶算法，原子操作保证多实例全局一致 |
| **智能重试** | 自实现重试逻辑（非 Spring 默认），失败后重新发布避免队列阻塞，最多 3 次重试 |
| **数据一致性** | 解决生产者事务未提交导致消费者读取不到数据的经典双写问题（requeue 等待重试） |
| **实时进度** | 前端 SENDING 任务每 3 秒自动轮询，进度条平滑更新 |
| **发送抽象** | `SmsSender` 接口分离 Mock 与真实网关，替换一个 Bean 即可对接阿里云/腾讯云/Twilio |

---

## 系统架构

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
                          │  │ :3306 │               │  (DLX)→  │ │
                          │  │ 6 张表  │               │ sms.dlq   │ │
                          │  └───────┘               └───────────┘ │
                          └──────────────────────────────────────────┘
```

**消息流转：**

```
POST /api/tasks
      │
      ▼
TaskService (拆分手机号→明细, 黑名单/退订过滤)
      │
      ▼
MessageProducer (逐条发布到 sms.exchange → sms.queue)
      │
      ▼
SmsConsumer (令牌桶限流 → MockSmsSender)
      │
      ├─ 成功 ──→ markDetailSuccess + basicAck
      │
      ├─ 失败(retryCount<3) ──→ markDetailRetry + retrySend + basicAck
      │
      └─ 失败(retryCount≥3) ──→ markDetailFail + basicNack → sms.dlq
```

---

## 技术栈

| 层级 | 技术 | 说明 |
|------|------|------|
| **框架** | Spring Boot 3.5.14 | 最新稳定版，Java 21 |
| **数据库** | MySQL 8.0 | JPA + Hibernate 自动建表 |
| **消息队列** | RabbitMQ 4.0 | 死信交换机 + 手动 ACK |
| **缓存** | Redis 7 | Lua 脚本令牌桶限流 |
| **前端** | Thymeleaf + Bootstrap 5 | 单页应用，标签式布局 |
| **构建** | Maven + Docker 多阶段 | 无需本地安装 Maven |
| **加密** | AES-256 (JCA) | API 密钥加密存储 |
| **CSV** | Jackson CSV | 失败明细导出（UTF-8 BOM） |

---

## 功能清单

- [x] 运营人员创建推送任务（手机号上传 / 从虚拟用户表选取 / 模板变量 / 定时发送）
- [x] 任务拆分为明细记录，异步入队发送
- [x] 手动 ACK + 重试（最多 3 次）+ 死信队列
- [x] 全局限流（Redis Lua 令牌桶，默认每秒 10 条）
- [x] 黑名单管理（添加/删除/列表查询）
- [x] 退订管理（添加/删除/列表查询）
- [x] 实时进度可视化（前端进度条 + 3 秒自动轮询）
- [x] 发送明细查看（状态/重试次数/失败原因）
- [x] 失败明细导出（CSV 格式，UTF-8 BOM 兼容 Excel）
- [x] API 密钥加密存储（AES-256）
- [x] 发送日志全追溯
- [x] Docker Compose 一键启动

---

## 快速启动

### 前置要求

- Docker Desktop（含 Docker Compose v2）
- 8GB+ 可用内存
- 端口 8080, 3306, 6379, 5672, 15672 未被占用

### 启动

```bash
# 1. 克隆项目
git clone <your-repo-url>
cd AsynSMS

# 2. 一键启动（首次需下载镜像+构建，约2-3分钟）
docker compose up -d

# 3. 验证
curl http://localhost:8080/actuator/health
# 返回 {"status":"UP"}

# 4. 浏览器访问
# 主界面:    http://localhost:8080
# RabbitMQ:  http://localhost:15672  (asynsms / asynsms123)
# MySQL:     localhost:3306          (asynsms / asynsms123)
```

### 停止

```bash
docker compose down        # 保留数据
docker compose down -v     # 清空数据
```

---

## API 文档

### 任务管理

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/tasks` | 创建任务（自动拆分+入队） |
| `GET` | `/api/tasks` | 任务列表（含进度百分比） |
| `GET` | `/api/tasks/{id}` | 任务详情 |
| `POST` | `/api/tasks/{id}/cancel` | 取消任务 |
| `GET` | `/api/tasks/{id}/details` | 发送明细列表 |
| `GET` | `/api/tasks/{id}/export-failures` | 导出失败明细 CSV |

### 黑名单管理

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/blacklist` | 黑名单列表 |
| `POST` | `/api/blacklist` | 添加黑名单 `{"phone":"...", "reason":"..."}` |
| `DELETE` | `/api/blacklist/{id}` | 删除黑名单 |

### 退订管理

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/unsubscribe` | 退订列表 |
| `POST` | `/api/unsubscribe` | 添加退订 |
| `DELETE` | `/api/unsubscribe/{id}` | 删除退订 |

### 其他

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/virtual-users` | 虚拟用户列表 |
| `GET` | `/` | 前端主页面 |
| `GET` | `/actuator/health` | 健康检查 |

### 创建任务示例

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "taskName": "双十一促销通知",
    "templateContent": "【AsynSMS】尊敬的{name}，双十一全场五折！退订回T",
    "phones": ["13800010001", "13800010002", "13800010003"],
    "scheduledAt": null
  }'
```

---

## 数据库设计

```
sms_task         短信任务主表
├── id, task_name, template_content
├── total_count, success_count, fail_count
├── status (PENDING/SENDING/COMPLETED/CANCELLED)
└── scheduled_at, created_at, updated_at

sms_detail       发送明细表
├── id, task_id (FK→sms_task), phone, content
├── status (PENDING/SUCCESS/FAIL/SKIPPED)
├── retry_count, fail_reason, sent_at
└── created_at

virtual_user     虚拟用户表（种子数据 x10）
blacklist        黑名单表
unsubscribe      退订管理表
api_credential   API 密钥表（AES-256 加密存储）
```

---

## 核心技术深入

### 1. 消息可靠性

```java
// RabbitMQConfig.java — 发布确认 + 退回处理
template.setConfirmCallback((correlationData, ack, cause) -> { ... });
template.setReturnsCallback(returned -> { ... });

// application.yml
spring.rabbitmq.publisher-confirm-type: correlated   // 发布确认
spring.rabbitmq.publisher-returns: true              // 不可路由退回
spring.rabbitmq.listener.simple.acknowledge-mode: manual  // 手动签收
```

**流程图：**
```
Publisher ──→ Exchange ──→ Queue ──→ Consumer
   │              │          │           │
   └─ Confirm ────┘          │           │
                              │           ├─ basicAck (成功)
                              │           └─ basicNack (失败→DLQ)
                              │
              不可路由 → Return Callback
```

### 2. 令牌桶限流实现（Redis Lua）

```lua
-- 原子操作获取令牌
local tokens = redis.call('HMGET', key, 'tokens', 'last_refill')
-- 按时间补充令牌
tokens = math.min(capacity, tokens + (elapsed * rate / 1000))
if tokens >= requested then
    tokens = tokens - requested
    allowed = 1
end
redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
```

### 3. 死信队列设计

```
sms.queue 参数:
  x-dead-letter-exchange: sms.dlx.exchange
  x-dead-letter-routing-key: sms.dlq

消费失败 → basicNack(requeue=false) → 自动路由至 sms.dlq
```

### 4. 数据一致性保障

针对生产者事务未提交导致的消费者读不到数据问题：
```java
// SmsConsumer.java — 消费者保护
if (detailOpt.isEmpty()) {
    Thread.sleep(200);          // 等待生产者事务提交
    channel.basicNack(..., true); // requeue 重试
    return;
}
```

---

## 项目结构

```
AsynSMS/
├── docker-compose.yml           # MySQL + Redis + RabbitMQ + App
├── Dockerfile                   # Maven 多阶段构建
├── pom.xml                      # Spring Boot 3.5.14
├── settings.xml                 # Maven 阿里云镜像
├── sql/init.sql                 # 6 张表 + 种子数据
├── src/main/java/com/asynsms/
│   ├── AsynSmsApplication.java  # 启动入口
│   ├── config/                  # RabbitMQ/Redis 配置
│   ├── entity/                  # 6 个实体 + 2 个枚举
│   ├── repository/              # 6 个 JPA Repository
│   ├── dto/                     # 5 个数据传输对象
│   ├── controller/              # 6 个控制器
│   ├── service/                 # 4 个核心服务
│   ├── component/               # RateLimiter (Redis Lua)
│   └── sms/                     # SmsSender 接口 + Mock 实现
├── src/main/resources/
│   ├── application.yml          # 完整配置
│   ├── application-docker.yml   # Docker 覆盖配置
│   └── templates/index.html     # 前端单页应用
└── src/test/
```

**代码统计：44 个文件，~3000 行代码**

---

## 使用指南

### 1. 部署

```bash
# 克隆并启动
git clone <your-repo-url>
cd AsynSMS
docker compose up -d

# 验证
curl http://localhost:8080/actuator/health
# 返回 {"status":"UP"} 表示启动成功
```

浏览器访问 `http://localhost:8080` 进入主界面。

### 2. 创建推送任务

**通过 Web 界面：**
1. 打开主界面，在"任务管理"标签页填写任务名称和短信内容
2. 手动输入手机号（每行一个），或点击"从虚拟用户选取"从内置的 10 个测试用户中选择
3. 短信内容支持 `{name}` 模板变量，发送时会自动替换为用户姓名
4. 可选设置定时发送时间，留空则立即发送
5. 点击"创建任务"

**通过 API：**
```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "taskName": "促销通知",
    "templateContent": "【AsynSMS】尊敬的{name}，全场五折！退订回T",
    "phones": ["13800010001", "13800010002", "13800010003"],
    "scheduledAt": null
  }'
```

### 3. 查看发送进度

- 任务列表自动每 3 秒刷新，进度条实时更新
- 点击任务行的眼睛图标查看每条明细的发送状态（SUCCESS / FAIL / SKIPPED）
- 状态说明：
  - **SUCCESS** — 发送成功
  - **FAIL** — 超过最大重试次数（3次），已进入死信队列
  - **SKIPPED** — 号码在黑名单或退订列表中，跳过发送
  - **PENDING** — 等待发送

### 4. 管理黑名单

切换到"黑名单"标签页：
- **添加**：输入手机号和原因，该号码将在后续所有任务中被自动跳过
- **删除**：从黑名单移除，后续任务正常发送

```bash
# API 方式
curl -X POST http://localhost:8080/api/blacklist \
  -H "Content-Type: application/json" \
  -d '{"phone":"13800010099","reason":"用户投诉骚扰"}'

curl -X DELETE http://localhost:8080/api/blacklist/1
```

### 5. 管理退订

切换到"退订"标签页：
- 功能与黑名单类似，适用于用户主动回复退订的场景
- 退订号码同样在任务创建时自动过滤

### 6. 导出失败明细

- 任务列表中，失败数 > 0 时会出现下载按钮
- 点击导出 CSV 文件，包含手机号、状态、重试次数、失败原因、发送时间
- CSV 使用 UTF-8 BOM 编码，Excel 直接打开中文不乱码

```bash
# API 方式
curl -O http://localhost:8080/api/tasks/1/export-failures
```

### 7. 监控与调试

| 地址 | 说明 | 账号/密码 |
|------|------|-----------|
| `http://localhost:8080` | 主界面 | — |
| `http://localhost:15672` | RabbitMQ 管理界面 | `asynsms` / `asynsms123` |
| `http://localhost:8080/actuator/health` | 健康检查 | — |

在 RabbitMQ 管理界面可查看 `sms.queue` 的消息吞吐和 `sms.dlq` 死信队列的堆积情况。

### 8. 配置调整

编辑 `src/main/resources/application-docker.yml` 后重建 App 容器：

```yaml
sms:
  mock:
    success-rate: 0.85     # 模拟成功率：0.3（多失败）~ 1.0（全部成功）
    delay-ms: 10           # 模拟发送延迟（毫秒）
  rate-limit:
    permits-per-second: 10 # 全局限流速率（条/秒）
  max-retry: 3             # 最大重试次数
```

```bash
docker compose up -d --build app
```

### 9. 停止与清理

```bash
docker compose down        # 停止服务，保留数据
docker compose down -v     # 停止服务并清空所有数据
```

---

## 运维与排障

后端运维与排障手册（RabbitMQ DLX/DLQ、Redis Lua 限流、MySQL 诊断、Docker Compose 健康检查）：

- 中文：[docs/troubleshooting.md](docs/troubleshooting.md)
- English: [docs/troubleshooting.en.md](docs/troubleshooting.en.md)
- 日本語: [docs/troubleshooting.ja.md](docs/troubleshooting.ja.md)

---

## License

MIT — 自由使用、修改、分发。

---

**Spring Boot + RabbitMQ + Redis + Docker**
