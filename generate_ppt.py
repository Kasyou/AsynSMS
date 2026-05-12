#!/usr/bin/env python3
"""Generate AsynSMS presentation PPT using python-pptx."""

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

# Colors
DARK_BLUE = RGBColor(0x1A, 0x3C, 0x6E)
MED_BLUE = RGBColor(0x2B, 0x5C, 0xA8)
LIGHT_BLUE = RGBColor(0x3B, 0x82, 0xF6)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BLACK = RGBColor(0x1A, 0x1A, 0x1A)
GRAY = RGBColor(0x66, 0x66, 0x66)
LIGHT_GRAY = RGBColor(0xF0, 0xF0, 0xF5)
DARK_GRAY = RGBColor(0x33, 0x33, 0x33)
GREEN = RGBColor(0x10, 0xB9, 0x81)
RED = RGBColor(0xEF, 0x44, 0x44)
AMBER = RGBColor(0xF5, 0x9E, 0x0B)

prs = Presentation()
prs.slide_width = Inches(13.333)  # 16:9 widescreen
prs.slide_height = Inches(7.5)

SW = prs.slide_width
SH = prs.slide_height

def add_bg(slide, color):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color

def add_text_box(slide, left, top, width, height, text, font_size=18, color=BLACK, bold=False, alignment=PP_ALIGN.LEFT, font_name='Microsoft YaHei'):
    txBox = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(font_size)
    p.font.color.rgb = color
    p.font.bold = bold
    p.font.name = font_name
    p.alignment = alignment
    return tf

def add_bullet_frame(slide, left, top, width, height, items, font_size=16, color=DARK_GRAY, font_name='Microsoft YaHei'):
    txBox = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = txBox.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.text = item
        p.font.size = Pt(font_size)
        p.font.color.rgb = color
        p.font.name = font_name
        p.space_after = Pt(6)
        p.level = 0
    return tf

def add_rect(slide, left, top, width, height, color=LIGHT_BLUE):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    return shape

def add_rounded_rect(slide, left, top, width, height, color, text='', font_size=14, font_color=WHITE):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    if text:
        tf = shape.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = text
        p.font.size = Pt(font_size)
        p.font.color.rgb = font_color
        p.font.name = 'Microsoft YaHei'
        p.alignment = PP_ALIGN.CENTER
        tf.paragraphs[0].space_before = Pt(0)
    return shape

def add_card(slide, left, top, width, height, title, body_lines, title_color=MED_BLUE):
    """Add a card-like box with title and body."""
    shape = add_rounded_rect(slide, left, top, width, height, WHITE)
    shape.shadow.inherit = False

    # Title
    add_text_box(slide, left + 0.2, top + 0.15, width - 0.4, 0.4, title, font_size=18, color=title_color, bold=True)

    # Body
    add_bullet_frame(slide, left + 0.2, top + 0.55, width - 0.4, height - 0.7, body_lines, font_size=13, color=GRAY)

def add_footer(slide, text="AsynSMS — 批量短信推送调度系统 | 面试演示"):
    add_text_box(slide, 0.5, 7.0, 12, 0.4, text, font_size=10, color=GRAY)

# ============================================================
# SLIDE 1: COVER
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
add_bg(slide, DARK_BLUE)

# Accent bar
add_rect(slide, 0, 0, 13.333, 0.06, LIGHT_BLUE)

# Title
add_text_box(slide, 1.5, 1.8, 10, 1.2, 'AsynSMS', font_size=72, color=WHITE, bold=True)
add_text_box(slide, 1.5, 2.9, 10, 0.7, '批量短信推送调度系统', font_size=36, color=RGBColor(0xBB, 0xCC, 0xEE))

# Subtitle
add_text_box(slide, 1.5, 4.0, 10, 0.5, 'Spring Boot + RabbitMQ + Redis + MySQL + Docker', font_size=22, color=RGBColor(0x88, 0xAA, 0xDD))
add_text_box(slide, 1.5, 4.5, 10, 0.5, '企业级消息调度架构  |  一键 Docker Compose 部署', font_size=18, color=GRAY)

# Tech badges
badges = ['Spring Boot 3.5', 'Java 21', 'RabbitMQ 4.0', 'Redis 7', 'MySQL 8.0', 'Docker']
x = 1.5
for b in badges:
    add_rounded_rect(slide, x, 5.5, 1.6, 0.45, MED_BLUE, b, font_size=13)
    x += 1.8

add_footer(slide)

# ============================================================
# SLIDE 2: PROJECT OVERVIEW
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(slide, WHITE)
add_rect(slide, 0, 0, 13.333, 0.06, LIGHT_BLUE)

add_text_box(slide, 0.8, 0.3, 11, 0.6, '项目概述', font_size=36, color=DARK_BLUE, bold=True)

add_text_box(slide, 0.8, 1.1, 11.5, 0.8,
    'AsynSMS 是一个面向面试展示的企业级批量短信推送调度系统，模拟真实短信网关的全链路异步处理流程。',
    font_size=18, color=DARK_GRAY)

# Feature cards
features = [
    ('批量任务管理', ['创建推送任务（手机号上传/虚拟用户选取）', '短信模板变量替换（{name}等）', '支持立即发送和定时发送']),
    ('异步消息调度', ['任务自动拆分为发送明细', 'RabbitMQ 异步队列逐条投递', '任务状态机：PENDING→SENDING→COMPLETED']),
    ('发送保障机制', ['全局限流（Redis Lua 令牌桶，10条/秒）', '失败自动重试（最多3次）', '死信队列兜底（3次失败后进入DLQ）']),
    ('管理 & 可视化', ['实时进度条（3秒自动刷新）', '黑名单/退订管理', '失败明细 CSV 导出（Excel兼容）']),
]

y = 2.1
for title, lines in features:
    add_card(slide, 0.8, y, 5.8, 1.2, title, lines)
    if y == 2.1:
        add_card(slide, 6.9, y, 5.8, 1.2, *features[1])
        y += 1.4
    else:
        add_card(slide, 6.9, y, 5.8, 1.2, *features[1])
        break

add_card(slide, 0.8, 4.9, 5.8, 1.2, *features[2])
add_card(slide, 6.9, 4.9, 5.8, 1.2, *features[3])

add_footer(slide)

# ============================================================
# SLIDE 3: SYSTEM ARCHITECTURE
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(slide, WHITE)
add_rect(slide, 0, 0, 13.333, 0.06, LIGHT_BLUE)

add_text_box(slide, 0.8, 0.3, 11, 0.6, '系统架构图', font_size=36, color=DARK_BLUE, bold=True)

# Architecture diagram using shapes
colors = {'mysql': RGBColor(0x44, 0x78, 0xB0), 'redis': RED, 'rabbitmq': AMBER, 'app': GREEN, 'browser': LIGHT_BLUE}

# Top: Browser
add_rounded_rect(slide, 4.5, 1.2, 4.3, 0.6, colors['browser'], 'Browser (localhost:8080)', font_size=16)
add_rounded_rect(slide, 5.8, 1.9, 1.5, 0.35, GRAY, 'HTTP/REST', font_size=11)

# Middle: Spring Boot App
add_rounded_rect(slide, 1.5, 2.5, 10.3, 1.0, RGBColor(0xF8, 0xF9, 0xFA), '', font_size=12, font_color=BLACK)
add_text_box(slide, 1.8, 2.6, 9.5, 0.8,
    'Spring Boot Application (:8080)\n'
    'TaskController → TaskService → MessageProducer  |  SmsConsumer → RateLimiter(Redis Lua) → SmsSender(Mock)',
    font_size=14, color=DARK_GRAY)

# Arrows from App to services
for x_pos, label in [(2.0, 'JPA'), (5.5, 'Lua'), (9.0, 'AMQP')]:
    add_text_box(slide, x_pos, 3.55, 1.5, 0.3, '↓ ' + label, font_size=11, color=GRAY, alignment=PP_ALIGN.CENTER)

# Bottom services
add_rounded_rect(slide, 0.8, 4.0, 3.0, 0.8, colors['mysql'], 'MySQL 8.0\nsms_task, sms_detail...\n(6 张表)', font_size=13)
add_rounded_rect(slide, 4.3, 4.0, 3.0, 0.8, colors['redis'], 'Redis 7\n令牌桶限流\nsms:rate-limit:bucket', font_size=13)
add_rounded_rect(slide, 7.8, 4.0, 3.0, 0.8, colors['rabbitmq'], 'RabbitMQ 4.0\nsms.queue → DLX\n→ sms.dlq', font_size=13)

# Flow description
add_text_box(slide, 0.8, 5.2, 11.5, 1.5,
    '消息流转: POST /api/tasks → TaskService(拆分+过滤) → MessageProducer → sms.exchange → sms.queue\n'
    '→ SmsConsumer(令牌桶限流→MockSmsSender) → 成功: markDetailSuccess+ACK | 失败: retrySend+ACK | 重试用尽: NACK→sms.dlq',
    font_size=14, color=DARK_GRAY)

add_footer(slide)

# ============================================================
# SLIDE 4: TECH STACK
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(slide, WHITE)
add_rect(slide, 0, 0, 13.333, 0.06, LIGHT_BLUE)

add_text_box(slide, 0.8, 0.3, 11, 0.6, '技术栈 & 选型理由', font_size=36, color=DARK_BLUE, bold=True)

tech_data = [
    ('Spring Boot 3.5.14', 'Java 21', '企业级主流框架，最新稳定版（2026.4）', '后端核心'),
    ('RabbitMQ 4.0', 'AMQP 0-9-1', '自带死信交换机，无需额外插件', '异步消息队列'),
    ('Redis 7', 'Lua Scripting', '原子令牌桶操作，保证分布式限流一致性', '缓存 / 限流'),
    ('MySQL 8.0', 'JPA + Hibernate', '关系型数据持久化，自动建表', '数据存储'),
    ('Thymeleaf', 'Bootstrap 5', '单 JAR 部署，无需独立前端构建', '前端渲染'),
    ('Docker Compose', 'Multi-stage Build', '一键启动全栈服务，面试官0配置验证', '容器编排'),
]

for i, (name, tech, reason, layer) in enumerate(tech_data):
    y = 1.3 + i * 0.9
    add_rounded_rect(slide, 0.8, y, 2.0, 0.6, MED_BLUE, layer, font_size=12)
    add_text_box(slide, 3.1, y + 0.05, 3.5, 0.3, name, font_size=16, color=DARK_GRAY, bold=True)
    add_text_box(slide, 3.1, y + 0.3, 3.5, 0.25, tech, font_size=12, color=GRAY)
    add_text_box(slide, 6.8, y + 0.1, 5.5, 0.4, reason, font_size=14, color=DARK_GRAY)

add_footer(slide)

# ============================================================
# SLIDE 5: KEY TECHNICAL CHALLENGES (1/2) - 消息可靠性
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(slide, WHITE)
add_rect(slide, 0, 0, 13.333, 0.06, LIGHT_BLUE)

add_text_box(slide, 0.8, 0.3, 11, 0.6, '核心技术难点（一）：消息可靠性', font_size=36, color=DARK_BLUE, bold=True)

# Reliability architecture
add_text_box(slide, 0.8, 1.1, 11.5, 0.4, '三重保障：Publisher Confirm → Manual ACK → Dead Letter Queue', font_size=20, color=MED_BLUE, bold=True)

reliability_items = [
    '① Publisher Confirm — RabbitMQ 确认消息到达交换机，ConfirmCallback 记录投递失败',
    '② Publisher Return  — 消息未路由到队列时触发 ReturnCallback，防止消息丢失',
    '③ Manual ACK       — 消费者处理成功后才签收（basicAck），失败不丢失',
    '④ Dead Letter Queue — basicNack(requeue=false) 自动路由到 sms.dlq，失败可追溯',
    '⑤ 消息持久化         — 队列和消息均设置为 durable，RabbitMQ 重启不丢失',
    '⑥ 幂等性保护         — 消费前检查 DB 状态，已处理直接 ACK 跳过，防止重复消费',
]
add_bullet_frame(slide, 0.8, 1.7, 11.5, 2.5, reliability_items, font_size=15, color=DARK_GRAY)

# Code snippet box
add_rounded_rect(slide, 0.8, 4.3, 11.5, 2.5, RGBColor(0x1E, 0x1E, 0x2E), '', font_size=11)
code_lines = (
    '// RabbitMQConfig.java — 发布确认 + 死信配置\n'
    'template.setConfirmCallback((data, ack, cause) -> { if (!ack) log.error(...); });\n'
    'template.setReturnsCallback(returned -> log.error(...));\n\n'
    '// 死信队列声明\n'
    'QueueBuilder.durable(SMS_QUEUE)\n'
    '    .withArgument("x-dead-letter-exchange", SMS_DLX_EXCHANGE)\n'
    '    .withArgument("x-dead-letter-routing-key", SMS_DLQ_ROUTING_KEY)\n'
    '    .build();'
)
add_text_box(slide, 1.2, 4.5, 11, 2.2, code_lines, font_size=12, color=RGBColor(0xA0, 0xC0, 0xFF), font_name='Consolas')

add_footer(slide)

# ============================================================
# SLIDE 6: KEY TECHNICAL CHALLENGES (2/2) - 限流 & 重试
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(slide, WHITE)
add_rect(slide, 0, 0, 13.333, 0.06, LIGHT_BLUE)

add_text_box(slide, 0.8, 0.3, 11, 0.6, '核心技术难点（二）：分布式限流 & 智能重试', font_size=36, color=DARK_BLUE, bold=True)

# Left: Rate Limiting
add_card(slide, 0.8, 1.2, 5.8, 3.0,
    'Redis Lua 令牌桶限流',
    ['全局限流：每秒 10 条（可配置），多实例共享',
     '令牌桶容量 20（允许短时突发 2 倍速率）',
     'Lua 脚本原子操作：HMGET → 计算 → HMSET',
     '本地阻塞等待（最多 5s），超时则 requeue',
     'TLS 场景可扩展：多租户按 AppId 分桶'],
    MED_BLUE)

# Right: Retry & DLQ
add_card(slide, 6.9, 1.2, 5.8, 3.0,
    '自实现重试 & 死信',
    ['不依赖 Spring 默认重试（会阻塞队列）',
     '失败后重新发布新消息(retryCount+1)，ACK 原消息',
     '最多 3 次重试后进入死信队列(sms.dlq)',
     '重试可扩展：指数退避延迟（当前直发）',
     'DLQ 消息持久化，可人工或定时任务重新投递'],
    AMBER)

# Code: Lua
add_rounded_rect(slide, 0.8, 4.5, 5.8, 2.5, RGBColor(0x1E, 0x1E, 0x2E), '', font_size=11)
lua_code = (
    '-- Lua 令牌桶原子脚本\n'
    'local tokens = redis.call(\'HMGET\', KEYS[1], \'tokens\', \'last_refill\')\n'
    'local elapsed = math.max(0, now - last_refill)\n'
    'tokens = math.min(capacity, tokens + (elapsed * rate / 1000))\n'
    'if tokens >= requested then\n'
    '    tokens = tokens - requested\n'
    '    allowed = 1\n'
    'end\n'
    'redis.call(\'HMSET\', KEYS[1], \'tokens\', tokens, \'last_refill\', now)'
)
add_text_box(slide, 1.2, 4.6, 5.2, 2.3, lua_code, font_size=11, color=RGBColor(0xA0, 0xC0, 0xFF), font_name='Consolas')

# Code: Consumer
add_rounded_rect(slide, 6.9, 4.5, 5.8, 2.5, RGBColor(0x1E, 0x1E, 0x2E), '', font_size=11)
consumer_code = (
    '// SmsConsumer.java — 重试 & 死信处理\n'
    'if (msg.getRetryCount() >= maxRetry) {\n'
    '    taskService.markDetailFail(...);\n'
    '    channel.basicNack(tag, false, false); // → DLQ\n'
    '} else if (sendFailed) {\n'
    '    messageProducer.retrySend(msg);\n'
    '    channel.basicAck(tag, false); // ACK原消息\n'
    '}\n\n'
    '// 事务一致性保护\n'
    'if (detailOpt.isEmpty()) {\n'
    '    channel.basicNack(tag, false, true); // requeue\n'
    '}'
)
add_text_box(slide, 7.3, 4.6, 5.2, 2.3, consumer_code, font_size=11, color=RGBColor(0xA0, 0xC0, 0xFF), font_name='Consolas')

add_footer(slide)

# ============================================================
# SLIDE 7: DATABASE & DATA MODEL
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(slide, WHITE)
add_rect(slide, 0, 0, 13.333, 0.06, LIGHT_BLUE)

add_text_box(slide, 0.8, 0.3, 11, 0.6, '数据模型 & 状态机', font_size=36, color=DARK_BLUE, bold=True)

# Tables
tables = [
    ('sms_task (任务主表)', 'id, task_name, template_content, total_count, success_count, fail_count, status, scheduled_at'),
    ('sms_detail (发送明细)', 'id, task_id(FK), phone, content, status, retry_count, fail_reason, sent_at'),
    ('blacklist (黑名单)', 'id, phone(UNIQUE), reason, created_at'),
    ('unsubscribe (退订)', 'id, phone(UNIQUE), reason, created_at'),
    ('virtual_user (虚拟用户)', 'id, name, phone(UNIQUE), email (种子数据x10)'),
    ('api_credential (密钥)', 'id, provider_name, api_key(加密), api_secret(加密), endpoint_url, is_active'),
]

y = 1.2
for name, cols in tables:
    add_rounded_rect(slide, 0.8, y, 2.8, 0.65, MED_BLUE, name, font_size=12)
    add_text_box(slide, 3.9, y + 0.1, 8.5, 0.45, cols, font_size=12, color=GRAY, font_name='Consolas')
    y += 0.75

# Status state machines
add_text_box(slide, 0.8, 6.0, 5, 0.4, '任务状态机', font_size=16, color=MED_BLUE, bold=True)
add_text_box(slide, 0.8, 6.4, 5, 0.4, 'PENDING → SENDING → COMPLETED / CANCELLED', font_size=14, color=DARK_GRAY, font_name='Consolas')

add_text_box(slide, 7, 6.0, 5, 0.4, '明细状态机', font_size=16, color=MED_BLUE, bold=True)
add_text_box(slide, 7, 6.4, 5.5, 0.4, 'PENDING → SUCCESS / FAIL / SKIPPED（黑名单/退订）', font_size=14, color=DARK_GRAY, font_name='Consolas')

add_footer(slide)

# ============================================================
# SLIDE 8: FRONTEND UI
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(slide, WHITE)
add_rect(slide, 0, 0, 13.333, 0.06, LIGHT_BLUE)

add_text_box(slide, 0.8, 0.3, 11, 0.6, '前端界面概览', font_size=36, color=DARK_BLUE, bold=True)

add_text_box(slide, 0.8, 1.0, 11.5, 0.4, 'Thymeleaf + Bootstrap 5 单页应用，Tab 式布局，实时轮询进度', font_size=18, color=GRAY)

ui_features = [
    ('创建任务区', ['任务名称、短信模板（支持{name}变量）', '手机号输入（手动 / 从虚拟用户表批量选取）', '定时发送（可选 datetime-local 选择器）', '实时提示：已选号码数量、创建结果反馈']),
    ('任务列表', ['表格展示：ID、名称、进度条（带百分比+动画）、成功/失败/总数', 'SENDING 任务每 3 秒自动轮询刷新进度', '操作按钮：查看详情（Modal）、取消任务、导出失败 CSV（失败时显示）']),
    ('黑名单 / 退订管理', ['独立 Tab 页，支持添加和删除', '添加后立即生效，新任务自动过滤黑名单+退订号码', '被过滤号码标记为 SKIPPED，不进入发送队列']),
]

y = 1.6
for title, lines in ui_features:
    add_card(slide, 0.8, y, 5.8, 1.7, title, lines)
    if y == 1.6:
        y += 1.9
    else:
        # Two bottom cards side by side
        add_card(slide, 0.8, 5.2, 5.8, 1.7, *ui_features[2])
        break

add_footer(slide)

# ============================================================
# SLIDE 9: DOCKER DEPLOYMENT
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(slide, WHITE)
add_rect(slide, 0, 0, 13.333, 0.06, LIGHT_BLUE)

add_text_box(slide, 0.8, 0.3, 11, 0.6, 'Docker Compose 一键部署', font_size=36, color=DARK_BLUE, bold=True)

add_text_box(slide, 0.8, 1.0, 11.5, 0.4, '面试官只需一条命令即可验证完整系统', font_size=18, color=GRAY)

# Service layout
services = [
    ('MySQL 8.0', ':3306', '6 张表自动建表\ninit.sql 种子数据', GREEN),
    ('Redis 7', ':6379', '令牌桶限流\nLua 原子操作', RED),
    ('RabbitMQ 4.0', ':5672 / :15672', 'sms.queue + sms.dlq\n管理界面', AMBER),
    ('Spring Boot App', ':8080', 'REST API + Thymeleaf\n多阶段构建（Maven→JRE）', MED_BLUE),
]

for i, (name, port, desc, color) in enumerate(services):
    x = 1.0 + i * 3.1
    add_rounded_rect(slide, x, 1.6, 2.8, 2.3, WHITE, '', font_size=12)
    shape = add_rounded_rect(slide, x, 1.6, 2.8, 0.5, color, name, font_size=16)
    add_text_box(slide, x + 0.2, 2.25, 2.4, 0.3, port, font_size=13, color=GRAY, font_name='Consolas')
    add_text_box(slide, x + 0.2, 2.7, 2.4, 1.0, desc, font_size=12, color=DARK_GRAY)

# Docker commands
add_rounded_rect(slide, 0.8, 4.3, 11.5, 2.8, RGBColor(0x1E, 0x1E, 0x2E), '', font_size=11)
docker_code = (
    '# 一键启动（首次构建 + 下载镜像，约 2-3 分钟）\n'
    'docker compose up -d\n\n'
    '# 查看服务状态\n'
    'docker compose ps\n'
    '# NAME               STATUS\n'
    '# asynsms-app        Up (healthy)\n'
    '# asynsms-mysql      Up (healthy)\n'
    '# asynsms-redis      Up (healthy)\n'
    '# asynsms-rabbitmq   Up (healthy)\n\n'
    '# 浏览器访问\n'
    '# 主界面:    http://localhost:8080\n'
    '# RabbitMQ:  http://localhost:15672  (asynsms / asynsms123)'
)
add_text_box(slide, 1.2, 4.4, 11, 2.6, docker_code, font_size=13, color=RGBColor(0xA0, 0xC0, 0xFF), font_name='Consolas')

add_footer(slide)

# ============================================================
# SLIDE 10: SUMMARY
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(slide, DARK_BLUE)
add_rect(slide, 0, 0, 13.333, 0.06, LIGHT_BLUE)

add_text_box(slide, 1.5, 0.8, 10, 0.8, '项目能力展示', font_size=42, color=WHITE, bold=True)

summary_items = [
    ('消息队列深度应用', 'RabbitMQ 发布确认 + 手动 ACK + 死信队列 + 重试机制，消息可靠性全链路覆盖'),
    ('分布式系统能力', 'Redis Lua 原子令牌桶限流、多实例全局一致、数据一致性（双写问题处理）'),
    ('工程化实践', 'Docker Compose 一键部署、多阶段构建、接口抽象（Mock↔真实网关一键切换）'),
    ('全栈能力', 'Spring Boot REST API + JPA 持久化 + Thymeleaf/Bootstrap 前端 + 实时进度轮询'),
    ('代码质量', '44 个文件 ~3000 行、统一 ApiResponse 响应格式、全局异常处理、幂等性保护'),
]

y = 1.9
for title, desc in summary_items:
    add_rounded_rect(slide, 1.5, y, 3.5, 0.55, MED_BLUE, title, font_size=15)
    add_text_box(slide, 5.3, y + 0.08, 7, 0.45, desc, font_size=14, color=RGBColor(0xCC, 0xDD, 0xFF))
    y += 0.75

# Bottom stats
stats = [('44', '源文件'), ('6', '数据库表'), ('16', 'REST API'), ('4', 'Docker 服务'), ('3', '重试次数'), ('10', '条/秒限流')]
x = 1.0
for num, label in stats:
    add_text_box(slide, x, 6.1, 1.8, 0.5, num, font_size=32, color=WHITE, bold=True, alignment=PP_ALIGN.CENTER)
    add_text_box(slide, x, 6.5, 1.8, 0.3, label, font_size=13, color=RGBColor(0x88, 0xAA, 0xDD), alignment=PP_ALIGN.CENTER)
    x += 2.0

add_footer(slide, 'AsynSMS — 感谢关注 | docker compose up -d 即可体验')

# ============================================================
# SAVE
# ============================================================
output_path = 'd:/WORKS/13-AI/BackendProject/AsynSMS/AsynSMS-Presentation.pptx'
prs.save(output_path)
print(f'PPT saved to: {output_path}')
print(f'Slides: {len(prs.slides)}')
