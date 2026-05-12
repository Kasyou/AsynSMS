package com.asynsms.service;

import com.asynsms.config.RabbitMQConfig;
import com.asynsms.dto.SmsMessage;
import com.asynsms.entity.DetailStatus;
import com.asynsms.entity.SmsDetail;
import com.asynsms.entity.SmsTask;
import com.asynsms.entity.TaskStatus;
import com.asynsms.repository.SmsDetailRepository;
import com.asynsms.repository.SmsTaskRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.amqp.rabbit.connection.CorrelationData;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.UUID;

@Slf4j
@Service
@RequiredArgsConstructor
public class MessageProducer {

    private final RabbitTemplate rabbitTemplate;
    private final SmsDetailRepository detailRepository;
    private final SmsTaskRepository taskRepository;

    /**
     * 将某个任务中所有 PENDING 状态的明细入队，并将任务状态置为 SENDING。
     */
    @Transactional
    public void enqueueTask(Long taskId) {
        SmsTask task = taskRepository.findById(taskId)
                .orElseThrow(() -> new RuntimeException("任务不存在: " + taskId));

        if (task.getStatus() != TaskStatus.PENDING) {
            log.warn("Task {} is not in PENDING status, skip enqueue", taskId);
            return;
        }

        List<SmsDetail> pendingDetails = detailRepository.findByTaskIdAndStatus(taskId, DetailStatus.PENDING);

        if (pendingDetails.isEmpty()) {
            log.info("Task {} has no PENDING details, marking as COMPLETED", taskId);
            task.setStatus(TaskStatus.COMPLETED);
            taskRepository.save(task);
            return;
        }

        // 任务状态 → SENDING
        task.setStatus(TaskStatus.SENDING);
        taskRepository.save(task);

        // 逐条入队
        for (SmsDetail detail : pendingDetails) {
            SmsMessage msg = SmsMessage.builder()
                    .detailId(detail.getId())
                    .taskId(taskId)
                    .phone(detail.getPhone())
                    .content(detail.getContent())
                    .retryCount(0)
                    .build();

            CorrelationData correlationData = new CorrelationData(UUID.randomUUID().toString());
            rabbitTemplate.convertAndSend(
                    RabbitMQConfig.SMS_EXCHANGE,
                    RabbitMQConfig.SMS_ROUTING_KEY,
                    msg,
                    correlationData
            );
        }

        log.info("Enqueued {} messages for task {}: {}", pendingDetails.size(), taskId, task.getTaskName());
    }

    /**
     * 重新入队（用于重试，retryCount + 1）。
     */
    public void retrySend(SmsMessage msg) {
        msg.setRetryCount(msg.getRetryCount() + 1);
        CorrelationData correlationData = new CorrelationData(UUID.randomUUID().toString());
        rabbitTemplate.convertAndSend(
                RabbitMQConfig.SMS_EXCHANGE,
                RabbitMQConfig.SMS_ROUTING_KEY,
                msg,
                correlationData
        );
    }
}
