package com.asynsms.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;
import lombok.Data;
import java.time.LocalDateTime;
import java.util.List;

@Data
public class CreateTaskRequest {

    @NotBlank(message = "任务名称不能为空")
    private String taskName;

    @NotBlank(message = "短信内容不能为空")
    private String templateContent;

    @NotEmpty(message = "手机号列表不能为空")
    private List<String> phones;

    /** 定时发送时间，null 表示立即发送 */
    private LocalDateTime scheduledAt;
}
