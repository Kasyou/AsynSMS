package com.asynsms.controller;

import com.asynsms.dto.ApiResponse;
import com.asynsms.dto.CreateTaskRequest;
import com.asynsms.dto.DetailResponse;
import com.asynsms.dto.TaskResponse;
import com.asynsms.entity.VirtualUser;
import com.asynsms.repository.SmsDetailRepository;
import com.asynsms.repository.VirtualUserRepository;
import com.asynsms.service.TaskService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/api")
@RequiredArgsConstructor
public class TaskController {

    private final TaskService taskService;
    private final VirtualUserRepository virtualUserRepository;
    private final SmsDetailRepository detailRepository;

    @PostMapping("/tasks")
    public ApiResponse<TaskResponse> createTask(@Valid @RequestBody CreateTaskRequest request) {
        TaskResponse task = taskService.createTask(request);
        return ApiResponse.ok(task);
    }

    @GetMapping("/tasks")
    public ApiResponse<List<TaskResponse>> listTasks() {
        return ApiResponse.ok(taskService.listTasks());
    }

    @GetMapping("/tasks/{id}")
    public ApiResponse<TaskResponse> getTask(@PathVariable Long id) {
        return ApiResponse.ok(taskService.getTask(id));
    }

    @PostMapping("/tasks/{id}/cancel")
    public ApiResponse<Void> cancelTask(@PathVariable Long id) {
        taskService.cancelTask(id);
        return ApiResponse.ok();
    }

    @GetMapping("/tasks/{id}/details")
    public ApiResponse<List<DetailResponse>> getTaskDetails(@PathVariable Long id) {
        List<DetailResponse> details = detailRepository.findByTaskId(id)
                .stream()
                .map(DetailResponse::from)
                .toList();
        return ApiResponse.ok(details);
    }

    @GetMapping("/virtual-users")
    public ApiResponse<List<VirtualUser>> listVirtualUsers() {
        return ApiResponse.ok(virtualUserRepository.findAll());
    }
}
