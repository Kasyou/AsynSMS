package com.asynsms.dto;

import com.asynsms.entity.SmsTask;
import lombok.Data;
import java.time.LocalDateTime;

@Data
public class TaskResponse {

    private Long id;
    private String taskName;
    private String templateContent;
    private int totalCount;
    private int successCount;
    private int failCount;
    private String status;
    private LocalDateTime scheduledAt;
    private LocalDateTime createdAt;
    private int progressPercent;

    public static TaskResponse from(SmsTask task) {
        TaskResponse r = new TaskResponse();
        r.setId(task.getId());
        r.setTaskName(task.getTaskName());
        r.setTemplateContent(task.getTemplateContent());
        r.setTotalCount(task.getTotalCount());
        r.setSuccessCount(task.getSuccessCount());
        r.setFailCount(task.getFailCount());
        r.setStatus(task.getStatus().name());
        r.setScheduledAt(task.getScheduledAt());
        r.setCreatedAt(task.getCreatedAt());
        if (task.getTotalCount() > 0) {
            r.setProgressPercent((task.getSuccessCount() + task.getFailCount()) * 100 / task.getTotalCount());
        }
        return r;
    }
}
