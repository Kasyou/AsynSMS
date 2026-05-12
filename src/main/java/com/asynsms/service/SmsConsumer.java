package com.asynsms.service;

import com.asynsms.component.RateLimiter;
import com.asynsms.dto.SmsMessage;
import com.asynsms.entity.DetailStatus;
import com.asynsms.repository.SmsDetailRepository;
import com.asynsms.sms.SmsResult;
import com.asynsms.sms.SmsSender;
import com.rabbitmq.client.Channel;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.amqp.rabbit.annotation.RabbitListener;
import org.springframework.amqp.support.AmqpHeaders;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.messaging.handler.annotation.Header;
import org.springframework.stereotype.Component;

import java.io.IOException;

/**
 * SMS 消息消费者 —— 手动 ACK + 重试 + 令牌桶限流 + 死信队列。
 *
 * 消息可靠性设计：
 *   1. 手动 ACK — 确保消息处理成功后才从队列移除
 *   2. 重试机制 — 失败后重新发布（retryCount+1），原消息 ACK
 *   3. 死信队列 — 超过最大重试次数后 basicNack(requeue=false) 自动路由到 DLQ
 *   4. 幂等保护 — 处理前检查明细状态，防止重复消费
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class SmsConsumer {

    private final SmsSender smsSender;
    private final RateLimiter rateLimiter;
    private final MessageProducer messageProducer;
    private final TaskService taskService;
    private final SmsDetailRepository detailRepository;

    @Value("${sms.max-retry:3}")
    private int maxRetry;

    @RabbitListener(queues = "sms.queue", ackMode = "MANUAL")
    public void onMessage(SmsMessage msg, Channel channel,
                          @Header(AmqpHeaders.DELIVERY_TAG) long deliveryTag) throws Exception {

        log.info("Consuming: detailId={}, phone={}, retry={}", msg.getDetailId(), msg.getPhone(), msg.getRetryCount());

        // ---- 数据一致性保护：生产者事务可能尚未提交，等待后重试 ----
        var detailOpt = detailRepository.findById(msg.getDetailId());
        if (detailOpt.isEmpty()) {
            log.warn("Detail not found (tx not committed?), requeue: detailId={}", msg.getDetailId());
            Thread.sleep(200); // 等 200ms 再 requeue，给生产者事务提交留时间
            channel.basicNack(deliveryTag, false, true);
            return;
        }
        var detail = detailOpt.get();

        // ---- 幂等保护：已处理过的直接 ACK ----
        if (detail.getStatus() == DetailStatus.SUCCESS || detail.getStatus() == DetailStatus.FAIL) {
            log.info("Idempotent skip: detailId={}, status={}", msg.getDetailId(), detail.getStatus());
            channel.basicAck(deliveryTag, false);
            return;
        }

        // ---- 超过最大重试次数 → 死信 ----
        if (msg.getRetryCount() >= maxRetry) {
            log.warn("Max retry reached: detailId={}, count={}", msg.getDetailId(), msg.getRetryCount());
            taskService.markDetailFail(msg.getDetailId(), msg.getTaskId(),
                    "超过最大重试次数(" + maxRetry + ")", msg.getRetryCount());
            channel.basicNack(deliveryTag, false, false); // no requeue → DLQ
            return;
        }

        // ---- 令牌桶限流（阻塞等待最多 5 秒） ----
        if (!rateLimiter.acquire(5000)) {
            log.warn("Rate limit timeout, requeue detailId={}", msg.getDetailId());
            channel.basicNack(deliveryTag, false, true); // requeue
            return;
        }

        // ---- 执行发送 ----
        try {
            SmsResult result = smsSender.send(msg.getPhone(), msg.getContent());

            if (result.isSuccess()) {
                taskService.markDetailSuccess(msg.getDetailId(), msg.getTaskId());
                channel.basicAck(deliveryTag, false);
            } else {
                // 失败但未达重试上限 → 重试
                taskService.markDetailRetry(msg.getDetailId(), result.getMessage());
                messageProducer.retrySend(msg);
                channel.basicAck(deliveryTag, false); // ACK 原消息，新消息已发布
            }
        } catch (Exception e) {
            log.error("Send exception detailId={}: {}", msg.getDetailId(), e.getMessage());
            taskService.markDetailRetry(msg.getDetailId(), "发送异常: " + e.getMessage());
            messageProducer.retrySend(msg);
            channel.basicAck(deliveryTag, false);
        }
    }
}
