package com.asynsms.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;
import java.io.Serializable;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class SmsMessage implements Serializable {

    private static final long serialVersionUID = 1L;

    private Long detailId;
    private Long taskId;
    private String phone;
    private String content;
    private int retryCount;
}
