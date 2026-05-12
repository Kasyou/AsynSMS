"""生成 AsynSMS 技术学习指南 Word 文档"""

from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

doc = Document()

# ========== 样式设置 ==========
style = doc.styles['Normal']
font = style.font
font.name = 'Calibri'
font.size = Pt(11)
style.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

for level in range(1, 4):
    h = doc.styles[f'Heading {level}']
    h.font.color.rgb = RGBColor(0x1A, 0x56, 0xDB)

def add_code_block(doc, code, language=""):
    """添加代码块样式段落"""
    for i, line in enumerate(code.strip().split('\n')):
        p = doc.add_paragraph()
        p.style = doc.styles['Normal']
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.left_indent = Cm(1)
        run = p.add_run(line)
        run.font.name = 'Consolas'
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
        if i == 0 and language:
            run_lang = p.add_run(f"  ← {language}")
            run_lang.font.size = Pt(8)
            run_lang.font.color.rgb = RGBColor(0x99, 0x99, 0x99)
    doc.add_paragraph()  # spacer

def add_note(doc, text, note_type="info"):
    """添加提示框"""
    colors = {"info": (0xE3, 0xF2, 0xFD), "warn": (0xFF, 0xF3, 0xE0), "tip": (0xE8, 0xF5, 0xE9)}
    c = colors.get(note_type, colors["info"])
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.5)
    run = p.add_run(f"{'💡' if note_type == 'tip' else 'ℹ️' if note_type == 'info' else '⚠️'} {text}")
    run.font.size = Pt(10)
    run.font.italic = True
    doc.add_paragraph()

# ============================================================
# 封面
# ============================================================
doc.add_paragraph()
title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = title.add_run('AsynSMS 技术学习指南')
run.font.size = Pt(28)
run.font.bold = True
run.font.color.rgb = RGBColor(0x1A, 0x56, 0xDB)

subtitle = doc.add_paragraph()
subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = subtitle.add_run('面向 Vibe Coding 工程师的完整技术手册')
run.font.size = Pt(14)
run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

doc.add_paragraph()
meta = doc.add_paragraph()
meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = meta.add_run('Spring Boot 3.5 + RabbitMQ 4.0 + Redis 7 + MySQL 8.0 + Docker')
run.font.size = Pt(11)
run.font.color.rgb = RGBColor(0x88, 0x88, 0x88)

doc.add_page_break()

# ============================================================
# 目录页
# ============================================================
doc.add_heading('目录', level=1)
toc_items = [
    '第一部分：项目概览 — 这是什么，为什么这样设计',
    '第二部分：技术栈逐层详解 — 每项技术的角色与价值',
    '第三部分：消息队列深入 — 异步、死信、可靠性',
    '第四部分：项目架构漫游 — 代码如何组织',
    '第五部分：关键技术实现 — 逐段讲解',
    '第六部分：Vibe Coding 工程师技能地图',
    '第七部分：动手实操 — 跑起来、改起来',
    '附录：常见面试/交流问题速答',
]
for item in toc_items:
    p = doc.add_paragraph(item)
    p.paragraph_format.space_after = Pt(4)

doc.add_page_break()

# ============================================================
# 第一部分：项目概览
# ============================================================
doc.add_heading('第一部分：项目概览', level=1)

doc.add_heading('1.1 这是什么？', level=2)
doc.add_paragraph(
    'AsynSMS 是一个批量短信推送调度系统。它的核心工作流程是：运营人员提交一批手机号 → '
    '系统将每条短信拆分为独立任务 → 通过消息队列异步发送 → 支持失败重试 → 实时展示进度。'
)
doc.add_paragraph(
    '举个具体例子：双十一期间，你需要给 10 万用户发送促销短信。你上传一个手机号列表，'
    '系统会逐条发送，失败的自动重试 3 次，还失败就丢进死信队列人工处理。整个过程你可以实时看到进度条在走。'
)

doc.add_heading('1.2 为什么用这些技术？', level=2)
doc.add_paragraph(
    '短信发送是一个典型的"慢操作"——调用运营商网关可能需要 100ms-2s。'
    '如果同步处理，10 万条短信要等几个小时。用消息队列异步化后：'
)
doc.add_paragraph('生产者（API）：接收请求，快速写入数据库，发布消息到队列，立刻返回"已受理"', style='List Bullet')
doc.add_paragraph('消费者（Worker）：从队列逐条取出消息，调用短信网关，记录结果', style='List Bullet')
doc.add_paragraph('消息队列充当"缓冲区"：生产者和消费者解耦，互不阻塞', style='List Bullet')

doc.add_paragraph(
    '在这个项目中，你不需要真的对接短信网关——MockSmsSender 会模拟 85% 的成功率，'
    '让你看到完整的重试、死信、进度统计流程。'
)

add_note(doc, '把 Mock 替换为真实网关只需写一个新的 SmsSender 实现类，整个系统的重试、限流、统计逻辑不需要任何改动。', 'tip')

doc.add_page_break()

# ============================================================
# 第二部分：技术栈详解
# ============================================================
doc.add_heading('第二部分：技术栈逐层详解', level=1)

# --- Spring Boot ---
doc.add_heading('2.1 Spring Boot 3.5（应用框架）', level=2)
doc.add_paragraph('Spring Boot 是 Java 生态中最主流的应用框架。在这个项目里它的核心职责是：')
doc.add_paragraph('依赖注入（IoC）：用 @Service、@Component、@Repository 标记组件，Spring 自动管理它们的创建和关联', style='List Bullet')
doc.add_paragraph('Web 层：@RestController 处理 HTTP 请求，返回 JSON 给前端', style='List Bullet')
doc.add_paragraph('数据访问：Spring Data JPA 让我们不需要手写 SQL，定义接口就能自动生成查询', style='List Bullet')
doc.add_paragraph('消息集成：spring-amqp 封装了 RabbitMQ 的连接、序列化、监听', style='List Bullet')
doc.add_paragraph('定时任务：@Scheduled 注解驱动定时扫描器', style='List Bullet')

doc.add_heading('你需要掌握的程度', level=3)
doc.add_paragraph(
    '能理解 @RestController / @Service / @Repository 的分层职责；'
    '知道 @Transactional 的作用（保证数据库操作的原子性）；'
    '能看懂 application.yml 配置文件。'
)

# --- MySQL ---
doc.add_heading('2.2 MySQL 8.0（持久化存储）', level=2)
doc.add_paragraph('MySQL 在这个项目中存储 6 张表（任务、明细、虚拟用户、黑名单、退订、API密钥）。')
doc.add_paragraph(
    '核心设计思路：sms_task 是"主表"，记录每个推送任务的聚合信息（总数、成功数、失败数、状态）。'
    'sms_detail 是"明细表"，一条短信一条记录，通过 task_id 外键关联到主表。'
    '这种"主-明细"设计让你可以按任务维度看汇总，也能按手机号维度查单条记录。'
)

doc.add_heading('你需要掌握的程度', level=3)
doc.add_paragraph(
    '能看懂建表 SQL（CREATE TABLE + 字段类型 + 索引）；理解外键约束；'
    '知道 utf8mb4 是什么（支持 emoji 和全量中文的 UTF-8 超集）。'
)

# --- Redis ---
doc.add_heading('2.3 Redis 7（缓存 / 分布式协调）', level=2)
doc.add_paragraph(
    '在这个项目中 Redis 只有一个用途：令牌桶限流器。但它展示了 Redis 最关键的能力——'
    'Lua 脚本的原子性操作。'
)
doc.add_paragraph(
    '为什么不用 Guava 本地限流？因为项目可能部署多个实例。本地限流器只能限制单个 JVM 的速率，'
    '两个实例加起来就是两倍速率。Redis 是一个独立进程，所有实例共享同一个令牌桶，做到真正的"全局限流"。'
)

doc.add_heading('你需要掌握的程度', level=3)
doc.add_paragraph(
    '知道 Redis 是内存键值数据库，速度快（微秒级）；理解什么叫"原子操作"——要么全执行，要么不执行；'
    '知道 Lua 脚本在 Redis 中的特殊地位：整个脚本作为一个原子命令执行。'
)

# --- RabbitMQ ---
doc.add_heading('2.4 RabbitMQ 4.0（消息队列）', level=2)
doc.add_paragraph(
    'RabbitMQ 是整个项目最核心的中间件。它是 AMQP 协议（Advanced Message Queuing Protocol）的实现。'
    '你需要理解以下核心概念：'
)

# RabbitMQ 概念表
table = doc.add_table(rows=7, cols=3)
table.style = 'Light Grid Accent 1'
headers = ['概念', '类比', '在项目中的角色']
for i, h in enumerate(headers):
    cell = table.rows[0].cells[i]
    cell.text = h
    for p in cell.paragraphs:
        for run in p.runs:
            run.font.bold = True

data = [
    ['Exchange（交换机）', '邮局的分拣中心', 'sms.exchange：接收消息，按 routing key 转发到对应 Queue'],
    ['Queue（队列）', '收件人的邮箱', 'sms.queue：存储待发送的短信消息，消费者从这里取'],
    ['Binding（绑定）', '分拣规则', 'routing key = "sms.queue" 的消息路由到 sms.queue'],
    ['Consumer（消费者）', '收件人', 'SmsConsumer：监听 sms.queue，逐条处理消息'],
    ['ACK（确认）', '签收回执', '手动 ACK：处理成功才从队列删除，防止消息丢失'],
    ['DLX / DLQ（死信）', '退信处理中心', '重试 3 次仍失败 → 路由到 sms.dlq 等待人工处理'],
]
for i, row_data in enumerate(data):
    for j, val in enumerate(row_data):
        table.rows[i + 1].cells[j].text = val

doc.add_paragraph()

doc.add_heading('你需要掌握的程度', level=3)
doc.add_paragraph(
    '能画出 Exchange → Queue → Consumer 的数据流向；理解"手动 ACK"和"自动 ACK"的区别；'
    '知道死信队列是什么——消息被拒绝（NACK）且不重新入队时，自动投递到另一个队列。'
)

# --- Docker ---
doc.add_heading('2.5 Docker Compose（容器编排）', level=2)
doc.add_paragraph(
    'Docker 把每个服务（MySQL、Redis、RabbitMQ、App）打包成一个独立容器，'
    'Docker Compose 用一份 YAML 文件定义所有容器的启动顺序、网络、数据卷。'
)
doc.add_paragraph(
    '关键概念：镜像（Image）是模板，容器（Container）是运行实例；'
    'docker-compose.yml 中 depends_on + healthcheck 保证 MySQL 先启动完毕，App 再启动；'
    '数据卷（Volume）让 MySQL 数据在容器删除后仍保留。'
)

doc.add_page_break()

# ============================================================
# 第三部分：消息队列深入
# ============================================================
doc.add_heading('第三部分：消息队列深入', level=1)

doc.add_heading('3.1 什么是异步消息队列？', level=2)
doc.add_paragraph(
    '同步：你打电话给朋友，必须等对方接听才能说话。'
    '异步：你发一条微信，对方有空再看。你发完就可以做别的事。'
)
doc.add_paragraph(
    '在软件中，"同步"意味着 HTTP 请求一直等待，直到短信真实发送完成才返回。"异步"意味着 API 把消息丢进队列后立刻返回，短信在后台慢慢发。'
)

doc.add_heading('3.2 为什么需要异步？', level=2)
doc.add_paragraph('削峰填谷：双十一瞬时 10 万条请求进来，队列缓冲后按固定速率消费，不会打垮短信网关', style='List Bullet')
doc.add_paragraph('解耦：发送逻辑崩溃不影响 API 接收新任务；API 挂了不影响已在队列中的消息被消费', style='List Bullet')
doc.add_paragraph('可靠性：消息持久化到磁盘，RabbitMQ 重启后消息不丢', style='List Bullet')

doc.add_heading('3.3 死信队列（DLQ）详解', level=2)
doc.add_paragraph('死信（Dead Letter）是指"无法被正常消费的消息"。三种情况会触发：')

doc.add_paragraph('消息被消费者拒绝（basicNack / basicReject）且 requeue=false', style='List Number')
doc.add_paragraph('消息在队列中存活超过 TTL（Time To Live）', style='List Number')
doc.add_paragraph('队列已满，无法容纳新消息', style='List Number')

doc.add_paragraph()
doc.add_paragraph('在本项目中，DLQ 的触发逻辑是这样的：')
add_code_block(doc, '''
// SmsConsumer.java — 超过最大重试次数后拒绝消息
if (msg.getRetryCount() >= maxRetry) {
    taskService.markDetailFail(msg.getDetailId(), msg.getTaskId(),
            "超过最大重试次数(" + maxRetry + ")", msg.getRetryCount());
    channel.basicNack(deliveryTag, false, false);  // requeue=false → 进入 DLQ
    return;
}
''', 'Java')

doc.add_paragraph(
    '这里的关键参数是 basicNack 的第三个参数 requeue：true 表示重新放回队列头部等待再次消费；'
    'false 表示不放回队列，消息根据队列的 x-dead-letter-exchange 配置自动路由到死信队列。'
)

doc.add_heading('3.4 消息可靠性的三重保障', level=2)
doc.add_paragraph('Publisher Confirm（发送端确认）— 消息成功到达 Broker 才认为发送成功', style='List Number')
doc.add_paragraph('Manual ACK（消费端手动签收）— 消费者处理成功后才从队列中移除消息', style='List Number')
doc.add_paragraph('Dead Letter Queue（死信队列）— 处理失败的消息有兜底，不会悄无声息地丢失', style='List Number')

doc.add_paragraph()
doc.add_paragraph('流程图：')
add_code_block(doc, '''
Publisher ──→ Exchange ──→ Queue ──→ Consumer
   │              │          │           │
   └─ Confirm ────┘          │           │
                              │           ├─ basicAck (成功 → 消息删除)
                              │           └─ basicNack (失败 → DLQ)
                              │
              不可路由 → Return Callback
''')

doc.add_heading('3.5 重试策略设计', level=2)
doc.add_paragraph(
    '本项目的重试不是用 Spring 的默认重试（会阻塞队列，因为消息处理失败后不 ACK 而是等待重试间隔），'
    '而是"重新发布"模式：消费失败后，ACK 原消息（从队列中移除），同时发布一条新消息（retryCount + 1）到队列末尾。'
    '这样做的好处是不阻塞后续消息。'
)
add_code_block(doc, '''
// 优雅重试：ACK 原消息 + 重新发布
taskService.markDetailRetry(msg.getDetailId(), result.getMessage());
messageProducer.retrySend(msg);   // retryCount+1 后重新发布
channel.basicAck(deliveryTag, false);  // 原消息已处理，ACK 掉
''', 'Java')

doc.add_page_break()

# ============================================================
# 第四部分：项目架构
# ============================================================
doc.add_heading('第四部分：项目架构漫游', level=1)

doc.add_heading('4.1 分层架构', level=2)
doc.add_paragraph('Spring Boot 项目通常按"三层架构"组织：')

table2 = doc.add_table(rows=5, cols=3)
table2.style = 'Light Grid Accent 1'
for i, h in enumerate(['层级', '包路径', '职责']):
    table2.rows[0].cells[i].text = h
    for p in table2.rows[0].cells[i].paragraphs:
        for r in p.runs:
            r.font.bold = True

layers = [
    ['Controller（控制器）', 'controller/', '接收 HTTP 请求，参数校验，调用 Service，返回 JSON'],
    ['Service（业务层）', 'service/', '核心业务逻辑：创建任务、拆分明细、进度统计、取消任务'],
    ['Repository（数据层）', 'repository/', '数据库操作接口，JPA 自动生成 SQL'],
    ['Domain（领域层）', 'entity/ + dto/', '数据模型定义：任务、明细、黑名单、请求/响应对象'],
]
for i, row in enumerate(layers):
    for j, val in enumerate(row):
        table2.rows[i + 1].cells[j].text = val

doc.add_paragraph()

doc.add_heading('4.2 关键组件', level=2)
doc.add_paragraph('除了三层架构，项目中还有这些横切组件：')

doc.add_paragraph('RabbitMQConfig — 定义 Exchange、Queue、Binding，以及消息序列化方式', style='List Bullet')
doc.add_paragraph('RedisConfig — 配置 Redis 连接和序列化', style='List Bullet')
doc.add_paragraph('RateLimiter — 独立的限流组件，封装 Redis Lua 脚本调用', style='List Bullet')
doc.add_paragraph('SmsSender（接口）+ MockSmsSender（实现）— 短信发送抽象层', style='List Bullet')
doc.add_paragraph('MessageProducer — 封装 RabbitMQ 发布逻辑（入队、重试）', style='List Bullet')
doc.add_paragraph('SmsConsumer — @RabbitListener 监听队列，消费消息', style='List Bullet')
doc.add_paragraph('TaskScanScheduler — @Scheduled 定时扫描（定时任务触发 + 卡住任务恢复）', style='List Bullet')

doc.add_heading('4.3 数据流全景', level=2)
add_code_block(doc, '''
POST /api/tasks
      │
      ▼
TaskService.createTask()
  ├─ 保存 sms_task 记录 (status=PENDING)
  ├─ 遍历手机号：
  │    ├─ 在黑名单/退订中 → sms_detail (status=SKIPPED)
  │    └─ 正常号码 → sms_detail (status=PENDING)
  └─ 立即发送 → MessageProducer.enqueueTask()
      │
      ▼
MessageProducer (查询 PENDING 明细 → 标记 task SENDING → 逐条发布到 RabbitMQ)
      │
      ▼
SmsConsumer.onMessage()  ← @RabbitListener 监听 sms.queue
  ├─ 数据一致性保护（detail 不存在 → requeue 等待事务提交）
  ├─ 幂等检查（已处理 → 直接 ACK）
  ├─ 超过重试次数 → basicNack(requeue=false) → DLQ
  ├─ 令牌桶限流（超时 → requeue）
  ├─ MockSmsSender.send()  ← 模拟发送
  │    ├─ 成功 → markDetailSuccess + basicAck
  │    └─ 失败 → markDetailRetry + retrySend + basicAck
  └─ checkAndComplete()  ← 没有 PENDING 明细时标记 COMPLETED
''')

doc.add_page_break()

# ============================================================
# 第五部分：关键技术实现
# ============================================================
doc.add_heading('第五部分：关键技术实现', level=1)

doc.add_heading('5.1 令牌桶限流（Redis Lua）', level=2)
doc.add_paragraph(
    '令牌桶算法就像一个水桶：以固定速率向桶中放入令牌（例如每秒 10 个），'
    '每个请求需要获取一个令牌才能执行。桶的容量有上限（20 个，即 2 倍 burst），'
    '防止瞬时流量过大。'
)
doc.add_paragraph('为什么用 Lua 脚本？')
doc.add_paragraph(
    '令牌桶需要"检查令牌数 → 扣减 → 更新时间"三个步骤。如果在 Java 代码中分三步调用 Redis，'
    '多线程并发会导致数据不一致。Lua 脚本在 Redis 内部原子执行，避免了并发问题。'
)
add_code_block(doc, '''
-- Redis Lua: 令牌桶原子操作
local key = KEYS[1]
local rate = tonumber(ARGV[1])      -- 每秒产生速率
local capacity = tonumber(ARGV[2])  -- 桶容量
local requested = tonumber(ARGV[3]) -- 本次请求令牌数
local now = tonumber(ARGV[4])       -- 当前毫秒时间戳

local tokens, last_refill = unpack(redis.call('HMGET', key, 'tokens', 'last_refill'))
tokens = tonumber(tokens) or capacity
last_refill = tonumber(last_refill) or now

-- 按流逝时间补充令牌
local elapsed = now - last_refill
tokens = math.min(capacity, tokens + (elapsed * rate / 1000))

local allowed = 0
if tokens >= requested then
    tokens = tokens - requested
    allowed = 1
end

redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
redis.call('EXPIRE', key, 60)
return {allowed, tokens}
''', 'Lua')

doc.add_heading('5.2 生产者-消费者的数据一致性', level=2)
doc.add_paragraph(
    '这是一个经典的分布式问题：生产者（创建任务）在数据库事务中写入 sms_detail 记录，'
    '然后在同一事务中发布消息到 RabbitMQ。但事务提交和消息到达消费者的时序不确定——'
    '消费者可能先收到消息，此时数据库事务还没提交，detail 记录查不到。'
)
doc.add_paragraph('解决方案：消费者端的保护逻辑')
add_code_block(doc, '''
// SmsConsumer.java — 数据一致性保护
var detailOpt = detailRepository.findById(msg.getDetailId());
if (detailOpt.isEmpty()) {
    // 生产者事务可能还没提交，等 200ms 后再试
    Thread.sleep(200);
    channel.basicNack(deliveryTag, false, true);  // requeue=true
    return;
}
''', 'Java')
doc.add_paragraph('这条逻辑的含义是："我没查到这条记录，可能是事务还没提交，把消息放回队列，下次再试。"')

doc.add_heading('5.3 幂等消费', level=2)
doc.add_paragraph(
    '幂等是指"同一个操作执行多次，结果和执行一次相同"。在消息队列中，消息可能被重复投递。'
    '如果一条消息被消费了两次，而系统不幂等，就会重复发送短信。'
)
doc.add_paragraph('本项目的幂等实现很简单：消费前检查数据库中的状态，已处理的直接 ACK。')
add_code_block(doc, '''
if (detail.getStatus() == DetailStatus.SUCCESS
        || detail.getStatus() == DetailStatus.FAIL) {
    channel.basicAck(deliveryTag, false);  // 已处理，跳过
    return;
}
''', 'Java')

doc.add_heading('5.4 任务状态机', level=2)
doc.add_paragraph('sms_task 的 status 字段遵循以下状态转移：')
add_code_block(doc, '''
PENDING ──→ SENDING ──→ COMPLETED
   │                      ↑
   └──→ CANCELLED         │ (recovery: 30s 扫描兜底)
''')
doc.add_paragraph('PENDING → SENDING：MessageProducer 开始发布消息时', style='List Bullet')
doc.add_paragraph('SENDING → COMPLETED：所有 DETAIL 都不再是 PENDING 时（消费者处理完最后一条）', style='List Bullet')
doc.add_paragraph('PENDING → CANCELLED：用户手动取消（仅 PENDING 状态可取消）', style='List Bullet')

add_note(doc, '如果消息丢失导致 detail 永久 PENDING，TaskScanScheduler 每 30 秒扫描一次会兜底处理：'
          '所有明细已处理完 → 标记 COMPLETED；超过 2 分钟仍有 PENDING → 重新入队。', 'info')

doc.add_page_break()

# ============================================================
# 第六部分：技能地图
# ============================================================
doc.add_heading('第六部分：Vibe Coding 工程师技能地图', level=1)

doc.add_paragraph(
    '作为 Vibe Coding 工程师（即借助 AI 辅助编程的开发者），你在使用/理解这个项目时，'
    '以下是按优先级排列的知识点。不需要精通每一项，但至少要能"聊清楚"。'
)

doc.add_heading('6.1 必须能说清楚（面试/交流高频问题）', level=2)

must_know = [
    ('消息队列的作用', '解耦、削峰、异步。能举一个实际场景例子（短信发送、订单处理、邮件推送）。'),
    ('ACK 和 NACK 的区别', 'ACK = 确认消费成功，消息从队列删除。NACK = 拒绝消息。NACK + requeue=true = 放回队列重试；NACK + requeue=false = 进入死信队列。'),
    ('死信队列是什么', '无法正常消费的消息的"垃圾桶"。三种触发条件：消息被拒绝(requeue=false)、消息TTL过期、队列满。'),
    ('为什么用 Redis 做限流', '多实例部署时，本地限流器各自为政。Redis 是独立进程，所有实例共享一个令牌桶。Lua 脚本保证原子性。'),
    ('手动 ACK vs 自动 ACK', '手动 ACK：消费者处理成功后显式告诉 RabbitMQ 删除消息。自动 ACK：消息一到消费者就删除，不管处理成不成功。生产环境必须手动 ACK。'),
    ('事务与消息的时序问题', '生产者事务未提交、消费者已收到消息 → 消费者查不到数据。解决方案：消费者检查 → 等待 → requeue 重试。'),
]
for title, desc in must_know:
    p = doc.add_paragraph()
    run = p.add_run(f'{title}：')
    run.font.bold = True
    p.add_run(desc)

doc.add_heading('6.2 应该能看懂（读代码和排错需要）', level=2)

should_know = [
    ('Spring Boot 分层', 'Controller → Service → Repository。请求从外到内，响应从内到外。'),
    ('@Transactional', '声明式事务。方法内所有数据库操作要么全成功，要么全回滚。'),
    ('JPA Repository', '定义接口继承 JpaRepository，自动生成 findById、save、deleteById 等方法。'),
    ('Docker Compose 结构', 'services / ports / volumes / networks / depends_on。能看懂 docker-compose.yml 就行。'),
    ('application.yml', 'Spring Boot 的配置文件。用缩进表示层级，--- 分隔不同 profile。'),
]
for title, desc in should_know:
    p = doc.add_paragraph()
    run = p.add_run(f'{title}：')
    run.font.bold = True
    p.add_run(desc)

doc.add_heading('6.3 进阶了解（加分项）', level=2)

advanced = [
    'Lua 脚本的原子性原理（Redis 单线程执行脚本）',
    'RabbitMQ 的 Exchange 类型（Direct / Topic / Fanout / Headers）',
    'Spring AMQP 的消息转换器（Jackson2JsonMessageConverter）',
    'JPA 的 N+1 查询问题及解决方案',
    'Docker 多阶段构建的原理和好处',
]
for item in advanced:
    doc.add_paragraph(item, style='List Bullet')

doc.add_page_break()

# ============================================================
# 第七部分：动手实操
# ============================================================
doc.add_heading('第七部分：动手实操', level=1)

doc.add_heading('7.1 跑起来', level=2)
add_code_block(doc, '''
cd AsynSMS
docker compose up -d
# 等 30 秒，然后访问 http://localhost:8080
''', 'Bash')

doc.add_heading('7.2 验证核心链路', level=2)
doc.add_paragraph('创建你的第一个任务，观察完整流转：')
doc.add_paragraph('浏览器打开 http://localhost:8080', style='List Number')
doc.add_paragraph('输入任务名称和短信内容', style='List Number')
doc.add_paragraph('点击"从虚拟用户选取"，勾选 5 个号码', style='List Number')
doc.add_paragraph('点击创建，观察进度条在 10 秒内从 0% 走到 ~80-100%', style='List Number')
doc.add_paragraph('点击眼睛图标查看每条明细的状态', style='List Number')
doc.add_paragraph('打开 http://localhost:15672 (asynsms/asynsms123) 查看队列消息数', style='List Number')

doc.add_heading('7.3 修改一个参数观察变化', level=2)
doc.add_paragraph('编辑 src/main/resources/application-docker.yml，把 mock.success-rate 从 0.85 改成 0.3：')
add_code_block(doc, '''
sms:
  mock:
    success-rate: 0.3   # 只有 30% 成功率，大量消息会重试和进入 DLQ
''', 'YAML')
doc.add_paragraph('然后重建 App 容器：')
add_code_block(doc, '''
docker compose up -d --build app
''', 'Bash')
doc.add_paragraph('再创建一个任务，观察效果：大量 FAIL 状态、重试次数增长、死信队列堆积。')

doc.add_heading('7.4 手动触发死信', level=2)
doc.add_paragraph('如果想快速看到死信效果，把 max-retry 改成 1：')
add_code_block(doc, '''
sms:
  max-retry: 1   # 只重试 1 次就进死信
''', 'YAML')
doc.add_paragraph('这样在 success-rate=0.3 时，大部分消息在第一次失败后只重试一次就进死信队列。')

doc.add_heading('7.5 阅读代码的建议顺序', level=2)
doc.add_paragraph('不要从 main 函数开始看。按数据流顺序读：')
reading_order = [
    ('TaskController.java', '→ 看 createTask 方法，了解 API 入口'),
    ('TaskService.java', '→ 看 createTask 如何拆分手机号和过滤黑名单'),
    ('MessageProducer.java', '→ 看消息如何发布到 RabbitMQ'),
    ('SmsConsumer.java', '→ 看消费端的完整逻辑（限流→发送→重试→死信）'),
    ('RateLimiter.java', '→ 看 Redis Lua 令牌桶的具体实现'),
    ('RabbitMQConfig.java', '→ 看 Exchange/Queue/DLX 的拓扑定义'),
]
for i, (file, desc) in enumerate(reading_order, 1):
    doc.add_paragraph(f'{i}. {file} {desc}')

doc.add_page_break()

# ============================================================
# 附录
# ============================================================
doc.add_heading('附录：常见问题速答', level=1)

faq = [
    ('Q: 这个项目能在生产环境用吗？',
     'A: 架构设计是生产级的，但需要：(1) 替换 MockSmsSender 为真实网关；(2) 把 AES 密钥移到环境变量或 KMS；(3) 加认证鉴权（Spring Security）；(4) 加监控告警（Prometheus + Grafana）。'),
    ('Q: 为什么不用 Kafka 而用 RabbitMQ？',
     'A: RabbitMQ 更适合"每个消息必须被处理且只处理一次"的场景（短信发送），有完善的手动 ACK 和 DLX 支持。Kafka 更适合日志、流式数据等高吞吐场景。两者都是主流选择，没有绝对的好坏。'),
    ('Q: 如果 RabbitMQ 挂了怎么办？',
     'A: 消息持久化到磁盘，RabbitMQ 重启后恢复。但生产环境建议 RabbitMQ 集群 + 镜像队列。另外 Publisher Confirm 会报错，生产者可以感知到 RabbitMQ 不可用并做降级处理。'),
    ('Q: 限流速率怎么确定？',
     'A: 根据短信网关的 QPS 限制。比如阿里云短信单账号默认 100 条/秒，就把 permits-per-second 设为 100。Mock 模式下设为 10 只是为了方便观察限流效果。'),
    ('Q: 如果数据库和消息队列不同步怎么办？',
     'A: 这就是第 5.2 节讲的"双写问题"。本项目的解决方案是消费者侧等待+requeue。更严格的方案是"事务发件箱模式（Transactional Outbox）"或使用 RabbitMQ 的事务消息。'),
    ('Q: 前端进度条是怎么更新的？',
     'A: 前端 JavaScript 每 3 秒调用 GET /api/tasks 获取任务列表，progressPercent = (successCount + failCount) / totalCount × 100。只对 SENDING 状态的任务自动轮询。'),
]

for q, a in faq:
    p = doc.add_paragraph()
    run = p.add_run(q)
    run.font.bold = True
    doc.add_paragraph(a)
    doc.add_paragraph()

# ============================================================
# 保存
# ============================================================
doc.save('AsynSMS-Learning-Guide.docx')
print('Word document saved: AsynSMS-Learning-Guide.docx')
