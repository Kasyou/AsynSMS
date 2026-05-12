package com.asynsms.dto;

import com.asynsms.entity.SmsDetail;
import lombok.Data;
import java.time.LocalDateTime;

@Data
public class DetailResponse {

    private Long id;
    private Long taskId;
    private String phone;
    private String content;
    private String status;
    private int retryCount;
    private String failReason;
    private LocalDateTime sentAt;
    private LocalDateTime createdAt;

    public static DetailResponse from(SmsDetail d) {
        DetailResponse r = new DetailResponse();
        r.setId(d.getId());
        r.setTaskId(d.getTaskId());
        r.setPhone(d.getPhone());
        r.setContent(d.getContent());
        r.setStatus(d.getStatus().name());
        r.setRetryCount(d.getRetryCount());
        r.setFailReason(d.getFailReason());
        r.setSentAt(d.getSentAt());
        r.setCreatedAt(d.getCreatedAt());
        return r;
    }
}
