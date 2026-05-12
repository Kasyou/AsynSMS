package com.asynsms.sms;

import lombok.AllArgsConstructor;
import lombok.Data;

@Data
@AllArgsConstructor
public class SmsResult {

    private boolean success;
    private String message;   // 失败时记录原因

    public static SmsResult ok() {
        return new SmsResult(true, "OK");
    }

    public static SmsResult fail(String reason) {
        return new SmsResult(false, reason);
    }
}
