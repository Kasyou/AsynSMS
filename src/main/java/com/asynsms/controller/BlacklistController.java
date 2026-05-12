package com.asynsms.controller;

import com.asynsms.dto.ApiResponse;
import com.asynsms.entity.Blacklist;
import com.asynsms.repository.BlacklistRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/blacklist")
@RequiredArgsConstructor
public class BlacklistController {

    private final BlacklistRepository blacklistRepository;

    @GetMapping
    public ApiResponse<List<Blacklist>> list() {
        return ApiResponse.ok(blacklistRepository.findAll());
    }

    @PostMapping
    public ApiResponse<Blacklist> add(@RequestBody Map<String, String> body) {
        String phone = body.get("phone");
        if (phone == null || phone.isBlank()) {
            return ApiResponse.error(400, "手机号不能为空");
        }
        if (blacklistRepository.existsByPhone(phone)) {
            return ApiResponse.error(400, "该号码已在黑名单中");
        }
        Blacklist entry = Blacklist.builder()
                .phone(phone)
                .reason(body.getOrDefault("reason", ""))
                .build();
        return ApiResponse.ok(blacklistRepository.save(entry));
    }

    @DeleteMapping("/{id}")
    public ApiResponse<Void> remove(@PathVariable Long id) {
        blacklistRepository.deleteById(id);
        return ApiResponse.ok();
    }
}
