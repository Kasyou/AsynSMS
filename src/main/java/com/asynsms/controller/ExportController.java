package com.asynsms.controller;

import com.asynsms.entity.DetailStatus;
import com.asynsms.entity.SmsDetail;
import com.asynsms.repository.SmsDetailRepository;
import com.fasterxml.jackson.databind.SequenceWriter;
import com.fasterxml.jackson.dataformat.csv.CsvMapper;
import com.fasterxml.jackson.dataformat.csv.CsvSchema;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.*;

import jakarta.servlet.http.HttpServletResponse;
import java.io.OutputStreamWriter;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.List;

@RestController
@RequestMapping("/api")
@RequiredArgsConstructor
public class ExportController {

    private final SmsDetailRepository detailRepository;

    /**
     * 导出指定任务的失败明细为 CSV。
     */
    @GetMapping("/tasks/{taskId}/export-failures")
    public void exportFailures(@PathVariable Long taskId, HttpServletResponse response) throws Exception {
        List<SmsDetail> failures = detailRepository.findByTaskIdAndStatus(taskId, DetailStatus.FAIL);

        String filename = "failures_task_" + taskId + ".csv";
        String encoded = URLEncoder.encode(filename, StandardCharsets.UTF_8).replace("+", "%20");

        response.setContentType(MediaType.valueOf("text/csv; charset=UTF-8").toString());
        response.setHeader(HttpHeaders.CONTENT_DISPOSITION,
                ContentDisposition.attachment().filename(encoded).build().toString());

        // 写入 UTF-8 BOM，确保 Excel 正确识别中文
        response.getOutputStream().write(0xEF);
        response.getOutputStream().write(0xBB);
        response.getOutputStream().write(0xBF);

        CsvMapper mapper = new CsvMapper();
        CsvSchema schema = CsvSchema.builder()
                .addColumn("phone")
                .addColumn("status")
                .addColumn("retryCount", CsvSchema.ColumnType.NUMBER)
                .addColumn("failReason")
                .addColumn("sentAt")
                .build()
                .withHeader();
        SequenceWriter writer = mapper.writer(schema).writeValues(new OutputStreamWriter(
                response.getOutputStream(), StandardCharsets.UTF_8));

        for (SmsDetail d : failures) {
            writer.write(CsvRow.from(d));
        }
        writer.close();
    }

    // CSV 行定义（扁平化 SmsDetail）
    public record CsvRow(String phone, String status, int retryCount, String failReason, String sentAt) {
        static CsvRow from(SmsDetail d) {
            return new CsvRow(
                    d.getPhone(),
                    d.getStatus().name(),
                    d.getRetryCount(),
                    d.getFailReason() != null ? d.getFailReason() : "",
                    d.getSentAt() != null ? d.getSentAt().toString() : ""
            );
        }
    }
}
