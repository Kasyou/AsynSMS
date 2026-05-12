package com.asynsms.entity;

public enum DetailStatus {
    PENDING,  // 待发送
    SUCCESS,  // 发送成功
    FAIL,     // 发送失败（已用尽重试）
    SKIPPED   // 被跳过（黑名单/退订）
}
