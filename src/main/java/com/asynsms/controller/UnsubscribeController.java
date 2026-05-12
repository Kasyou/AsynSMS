package com.asynsms.controller;

import com.asynsms.dto.ApiResponse;
import com.asynsms.entity.Unsubscribe;
import com.asynsms.repository.UnsubscribeRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/unsubscribe")
@RequiredArgsConstructor
public class UnsubscribeController {

    private final UnsubscribeRepository unsubscribeRepository;

    @GetMapping
    public ApiResponse<List<Unsubscribe>> list() {
        return ApiResponse.ok(unsubscribeRepository.findAll());
    }

    @PostMapping
    public ApiResponse<Unsubscribe> add(@RequestBody Map<String, String> body) {
        String phone = body.get("phone");
        if (phone == null || phone.isBlank()) {
            return ApiResponse.error(400, "手机号不能为空");
        }
        if (unsubscribeRepository.existsByPhone(phone)) {
            return ApiResponse.error(400, "该号码已退订");
        }
        Unsubscribe entry = Unsubscribe.builder()
                .phone(phone)
                .reason(body.getOrDefault("reason", ""))
                .build();
        return ApiResponse.ok(unsubscribeRepository.save(entry));
    }

    @DeleteMapping("/{id}")
    public ApiResponse<Void> remove(@PathVariable Long id) {
        unsubscribeRepository.deleteById(id);
        return ApiResponse.ok();
    }
}
