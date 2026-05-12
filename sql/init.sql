-- AsynSMS Database Schema
-- 由 docker-entrypoint-initdb.d 自动执行
SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS sms_task (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    task_name       VARCHAR(200)    NOT NULL COMMENT '任务名称',
    template_content VARCHAR(500)   NOT NULL COMMENT '短信模板内容',
    total_count     INT             NOT NULL DEFAULT 0 COMMENT '总发送数',
    success_count   INT             NOT NULL DEFAULT 0 COMMENT '成功数',
    fail_count      INT             NOT NULL DEFAULT 0 COMMENT '失败数',
    status          VARCHAR(20)     NOT NULL DEFAULT 'PENDING' COMMENT 'PENDING / SENDING / COMPLETED / CANCELLED',
    scheduled_at    DATETIME        NULL COMMENT '定时发送时间, NULL表示立即发送',
    created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_status (status),
    INDEX idx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='短信任务表';

CREATE TABLE IF NOT EXISTS sms_detail (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    task_id         BIGINT          NOT NULL COMMENT '关联任务ID',
    phone           VARCHAR(20)     NOT NULL COMMENT '手机号',
    content         VARCHAR(500)    NOT NULL COMMENT '实际发送内容（模板变量已替换）',
    status          VARCHAR(20)     NOT NULL DEFAULT 'PENDING' COMMENT 'PENDING / SUCCESS / FAIL / SKIPPED',
    retry_count     INT             NOT NULL DEFAULT 0 COMMENT '已重试次数',
    fail_reason     VARCHAR(500)    NULL COMMENT '失败原因',
    sent_at         DATETIME        NULL COMMENT '实际发送时间',
    created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_task_id (task_id),
    INDEX idx_status (status),
    INDEX idx_phone (phone),
    CONSTRAINT fk_detail_task FOREIGN KEY (task_id) REFERENCES sms_task(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='短信发送明细表';

CREATE TABLE IF NOT EXISTS virtual_user (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    name            VARCHAR(100)    NOT NULL COMMENT '姓名',
    phone           VARCHAR(20)     NOT NULL COMMENT '手机号',
    email           VARCHAR(200)    NULL COMMENT '邮箱',
    created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE INDEX uq_phone (phone)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='虚拟用户表（模拟真实用户数据源）';

CREATE TABLE IF NOT EXISTS blacklist (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    phone           VARCHAR(20)     NOT NULL COMMENT '手机号',
    reason          VARCHAR(500)    NULL COMMENT '加入黑名单原因',
    created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE INDEX uq_phone (phone)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='黑名单表';

CREATE TABLE IF NOT EXISTS unsubscribe (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    phone           VARCHAR(20)     NOT NULL COMMENT '手机号',
    reason          VARCHAR(500)    NULL COMMENT '退订原因',
    created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE INDEX uq_phone (phone)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='退订管理表';

CREATE TABLE IF NOT EXISTS api_credential (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    provider_name   VARCHAR(100)    NOT NULL COMMENT '短信网关名称',
    api_key         VARCHAR(500)    NOT NULL COMMENT '加密后的API Key',
    api_secret      VARCHAR(500)    NOT NULL COMMENT '加密后的API Secret',
    endpoint_url    VARCHAR(500)    NULL COMMENT '网关地址',
    is_active       TINYINT(1)      NOT NULL DEFAULT 1,
    created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='API密钥存储表（加密存储）';

-- 插入虚拟用户测试数据
INSERT INTO virtual_user (name, phone, email) VALUES
('张三', '13800010001', 'zhangsan@example.com'),
('李四', '13800010002', 'lisi@example.com'),
('王五', '13800010003', 'wangwu@example.com'),
('赵六', '13800010004', 'zhaoliu@example.com'),
('孙七', '13800010005', 'sunqi@example.com'),
('周八', '13800010006', 'zhouba@example.com'),
('吴九', '13800010007', 'wujiu@example.com'),
('郑十', '13800010008', 'zhengshi@example.com'),
('陈一', '13800010009', 'chenyi@example.com'),
('林二', '13800010010', 'liner@example.com');

-- 插入一条测试黑名单
INSERT INTO blacklist (phone, reason) VALUES
('13800010099', '测试黑名单号码：投诉骚扰');
