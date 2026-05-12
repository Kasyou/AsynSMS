package com.asynsms.service;

import com.asynsms.dto.CreateTaskRequest;
import com.asynsms.dto.TaskResponse;
import com.asynsms.entity.*;
import com.asynsms.repository.*;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

@Slf4j
@Service
@RequiredArgsConstructor
public class TaskService {

    private final SmsTaskRepository taskRepository;
    private final SmsDetailRepository detailRepository;
    private final BlacklistRepository blacklistRepository;
    private final UnsubscribeRepository unsubscribeRepository;
    private final MessageProducer messageProducer;

    /**
     * 创建推送任务，将手机号拆分为发送明细记录。
     * 立即发送的任务直接入队，定时任务由 Scheduler 在预定时间入队。
     */
    @Transactional
    public TaskResponse createTask(CreateTaskRequest request) {
        // 1. 创建任务主记录
        SmsTask task = SmsTask.builder()
                .taskName(request.getTaskName())
                .templateContent(request.getTemplateContent())
                .totalCount(request.getPhones().size())
                .status(TaskStatus.PENDING)
                .scheduledAt(request.getScheduledAt())
                .build();
        task = taskRepository.save(task);

        // 2. 拆分手机号为明细记录
        for (String phone : request.getPhones()) {
            DetailStatus detailStatus = DetailStatus.PENDING;

            if (blacklistRepository.existsByPhone(phone) || unsubscribeRepository.existsByPhone(phone)) {
                detailStatus = DetailStatus.SKIPPED;
            }

            SmsDetail detail = SmsDetail.builder()
                    .taskId(task.getId())
                    .phone(phone)
                    .content(request.getTemplateContent())
                    .status(detailStatus)
                    .build();
            detailRepository.save(detail);
        }

        log.info("Task created: id={}, name={}, total={}", task.getId(), task.getTaskName(), task.getTotalCount());

        // 3. 立即发送 → 入队；定时发送 → 等待调度器触发
        if (request.getScheduledAt() == null) {
            messageProducer.enqueueTask(task.getId());
            task = taskRepository.findById(task.getId()).orElse(task);
        }

        return TaskResponse.from(task);
    }

    public List<TaskResponse> listTasks() {
        return taskRepository.findAllByOrderByCreatedAtDesc()
                .stream()
                .map(TaskResponse::from)
                .toList();
    }

    public TaskResponse getTask(Long taskId) {
        SmsTask task = taskRepository.findById(taskId)
                .orElseThrow(() -> new RuntimeException("任务不存在: " + taskId));
        return TaskResponse.from(task);
    }

    @Transactional
    public void cancelTask(Long taskId) {
        SmsTask task = taskRepository.findById(taskId)
                .orElseThrow(() -> new RuntimeException("任务不存在: " + taskId));
        if (task.getStatus() == TaskStatus.CANCELLED) {
            throw new RuntimeException("任务已取消");
        }
        if (task.getStatus() == TaskStatus.COMPLETED) {
            throw new RuntimeException("任务已完成，无法取消");
        }
        if (task.getStatus() == TaskStatus.SENDING) {
            throw new RuntimeException("任务发送中，无法取消");
        }
        task.setStatus(TaskStatus.CANCELLED);
        taskRepository.save(task);
        detailRepository.cancelPendingByTaskId(taskId, DetailStatus.SKIPPED);
        log.info("Task cancelled: id={}", taskId);
    }

    // ==================== 消费者进度更新 ====================

    @Transactional
    public void markDetailSuccess(Long detailId, Long taskId) {
        detailRepository.findById(detailId).ifPresent(detail -> {
            if (detail.getStatus() == DetailStatus.SUCCESS) return; // 幂等
            detail.setStatus(DetailStatus.SUCCESS);
            detail.setSentAt(java.time.LocalDateTime.now());
            detailRepository.save(detail);
        });
        taskRepository.findById(taskId).ifPresent(task -> {
            task.setSuccessCount(task.getSuccessCount() + 1);
            taskRepository.save(task);
            checkAndComplete(task);
        });
    }

    @Transactional
    public void markDetailRetry(Long detailId, String reason) {
        detailRepository.findById(detailId).ifPresent(detail -> {
            detail.setRetryCount(detail.getRetryCount() + 1);
            detail.setFailReason(reason);
            detailRepository.save(detail);
        });
    }

    @Transactional
    public void markDetailFail(Long detailId, Long taskId, String reason, int retryCount) {
        detailRepository.findById(detailId).ifPresent(detail -> {
            if (detail.getStatus() == DetailStatus.FAIL) return; // 幂等
            detail.setStatus(DetailStatus.FAIL);
            detail.setFailReason(reason);
            detail.setRetryCount(retryCount);
            detailRepository.save(detail);
        });
        taskRepository.findById(taskId).ifPresent(task -> {
            task.setFailCount(task.getFailCount() + 1);
            taskRepository.save(task);
            checkAndComplete(task);
        });
    }

    /**
     * 检查任务是否全部处理完毕：当没有 PENDING 明细且任务状态为 SENDING 时，标记完成。
     * 注意：SKIPPED 明细（黑名单/退订）不参与入队统计，所以不依赖 totalCount 做减法。
     */
    private void checkAndComplete(SmsTask task) {
        if (task.getStatus() != TaskStatus.SENDING) return;
        long pendingCount = detailRepository.countByTaskIdAndStatus(task.getId(), DetailStatus.PENDING);
        if (pendingCount == 0) {
            task.setStatus(TaskStatus.COMPLETED);
            taskRepository.save(task);
            log.info("Task COMPLETED: id={}, success={}, fail={}",
                    task.getId(), task.getSuccessCount(), task.getFailCount());
        }
    }
}
