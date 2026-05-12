package com.asynsms.service;

import com.asynsms.entity.DetailStatus;
import com.asynsms.entity.SmsTask;
import com.asynsms.entity.TaskStatus;
import com.asynsms.repository.SmsDetailRepository;
import com.asynsms.repository.SmsTaskRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.LocalDateTime;

/**
 * 定时调度器：定时任务入队 + SENDING 任务兜底完成。
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class TaskScanScheduler {

    private final SmsTaskRepository taskRepository;
    private final SmsDetailRepository detailRepository;
    private final MessageProducer messageProducer;

    /**
     * 每 5 秒扫描一次，将到达预定时间的 PENDING 任务入队。
     */
    @Scheduled(fixedRate = 5000)
    public void scanAndEnqueue() {
        var pendingTasks = taskRepository.findByStatusAndScheduledAtBefore(
                TaskStatus.PENDING, LocalDateTime.now());

        for (var task : pendingTasks) {
            if (task.getScheduledAt() != null) {
                log.info("Scheduled task triggered: id={}, name={}, scheduledAt={}",
                        task.getId(), task.getTaskName(), task.getScheduledAt());
                messageProducer.enqueueTask(task.getId());
            }
        }
    }

    /**
     * 每 30 秒检查 SENDING 任务：若所有明细已处理完则标记 COMPLETED，
     * 若超过 2 分钟仍有 PENDING 明细则重新入队（处理消息丢失场景）。
     */
    @Scheduled(fixedRate = 30000)
    public void recoverStaleSendingTasks() {
        var sendingTasks = taskRepository.findByStatus(TaskStatus.SENDING);
        var cutoff = LocalDateTime.now().minusMinutes(2);

        for (var task : sendingTasks) {
            long pendingCount = detailRepository.countByTaskIdAndStatus(task.getId(), DetailStatus.PENDING);

            if (pendingCount == 0) {
                task.setStatus(TaskStatus.COMPLETED);
                taskRepository.save(task);
                log.info("Task COMPLETED (recovery): id={}, success={}, fail={}",
                        task.getId(), task.getSuccessCount(), task.getFailCount());
            } else if (task.getUpdatedAt() != null && task.getUpdatedAt().isBefore(cutoff)) {
                log.warn("Task stuck, re-enqueue pending details: id={}, pendingCount={}", task.getId(), pendingCount);
                messageProducer.enqueueTask(task.getId());
            }
        }
    }
}
