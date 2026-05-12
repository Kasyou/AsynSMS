package com.asynsms.sms;

import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.util.Random;

/**
 * Mock 短信发送实现 —— 按配置概率模拟成功/失败。
 * 生产环境替换为本类的真实网关实现（如阿里云 SMS SDK）。
 */
@Slf4j
@Component
public class MockSmsSender implements SmsSender {

    private final Random random = new Random();

    @Value("${sms.mock.success-rate:0.85}")
    private double successRate;

    @Value("${sms.mock.delay-ms:100}")
    private long delayMs;

    @Override
    public SmsResult send(String phone, String content) {
        // 模拟网络延迟
        if (delayMs > 0) {
            try {
                Thread.sleep(delayMs);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }

        // 按配置概率模拟成功/失败
        if (random.nextDouble() < successRate) {
            log.debug("SMS sent successfully to {}", phone);
            return SmsResult.ok();
        } else {
            String[] reasons = {
                    "信号不稳定",
                    "网关超时",
                    "号码不在服务区",
                    "运营商限流拒绝",
                    "短信内容触发拦截"
            };
            String reason = reasons[random.nextInt(reasons.length)];
            log.warn("SMS failed to {}: {}", phone, reason);
            return SmsResult.fail(reason);
        }
    }
}
