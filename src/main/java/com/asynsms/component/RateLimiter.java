package com.asynsms.component;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.redis.core.RedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * 基于 Redis + Lua 的分布式令牌桶限流器。
 * 保证多实例部署时全局限流一致。
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class RateLimiter {

    private final RedisTemplate<String, String> redisTemplate;

    @Value("${sms.rate-limit.permits-per-second:10}")
    private int permitsPerSecond;

    private static final String BUCKET_KEY = "sms:rate-limit:bucket";
    private static final int CAPACITY = 20; // 桶容量 = 2秒的令牌，允许短时突发

    private final DefaultRedisScript<Long> tokenBucketScript = new DefaultRedisScript<>(
            """
            local key = KEYS[1]
            local capacity = tonumber(ARGV[1])
            local rate = tonumber(ARGV[2])
            local now = tonumber(ARGV[3])
            local requested = tonumber(ARGV[4])

            local bucket = redis.call('HMGET', key, 'tokens', 'last_refill')
            local tokens = tonumber(bucket[1])
            if tokens == nil then tokens = capacity end
            local last_refill = tonumber(bucket[2])
            if last_refill == nil then last_refill = now end

            -- 按时间补充令牌
            local elapsed = math.max(0, now - last_refill)
            tokens = math.min(capacity, tokens + (elapsed * rate / 1000))

            local allowed = 0
            if tokens >= requested then
                tokens = tokens - requested
                allowed = 1
            end

            redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
            redis.call('EXPIRE', key, 60)

            return allowed
            """,
            Long.class
    );

    /**
     * 尝试获取 1 个令牌。
     * @return true 表示获取成功，可以发送；false 表示被限流。
     */
    public boolean tryAcquire() {
        long now = System.currentTimeMillis();
        Long result = redisTemplate.execute(
                tokenBucketScript,
                List.of(BUCKET_KEY),
                String.valueOf(CAPACITY),
                String.valueOf(permitsPerSecond),
                String.valueOf(now),
                "1"
        );
        return result != null && result == 1L;
    }

    /**
     * 阻塞等待直到获取令牌（带超时）。
     * @param timeoutMs 最大等待毫秒数
     * @return true 获取成功，false 超时
     */
    public boolean acquire(long timeoutMs) {
        long deadline = System.currentTimeMillis() + timeoutMs;
        while (System.currentTimeMillis() < deadline) {
            if (tryAcquire()) {
                return true;
            }
            try {
                Thread.sleep(50); // 等待 50ms 后重试
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                return false;
            }
        }
        log.warn("Rate limit acquire timeout after {}ms", timeoutMs);
        return false;
    }
}
