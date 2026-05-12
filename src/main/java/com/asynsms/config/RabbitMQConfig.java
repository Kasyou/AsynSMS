package com.asynsms.config;

import org.springframework.amqp.core.*;
import org.springframework.amqp.rabbit.connection.ConnectionFactory;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.amqp.support.converter.Jackson2JsonMessageConverter;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class RabbitMQConfig {

    // ---- 交换机 ----
    public static final String SMS_EXCHANGE = "sms.exchange";
    public static final String SMS_DLX_EXCHANGE = "sms.dlx.exchange";

    // ---- 队列 ----
    public static final String SMS_QUEUE = "sms.queue";
    public static final String SMS_DLQ = "sms.dlq";

    // ---- 路由键 ----
    public static final String SMS_ROUTING_KEY = "sms.send";
    public static final String SMS_DLQ_ROUTING_KEY = "sms.dlq";

    // ---- 死信交换机 ----
    @Bean
    public DirectExchange smsDlxExchange() {
        return new DirectExchange(SMS_DLX_EXCHANGE);
    }

    // ---- 死信队列 ----
    @Bean
    public Queue smsDlq() {
        return QueueBuilder.durable(SMS_DLQ).build();
    }

    // ---- 绑定死信队列到死信交换机 ----
    @Bean
    public Binding smsDlqBinding() {
        return BindingBuilder.bind(smsDlq()).to(smsDlxExchange()).with(SMS_DLQ_ROUTING_KEY);
    }

    // ---- 主交换机 ----
    @Bean
    public DirectExchange smsExchange() {
        return new DirectExchange(SMS_EXCHANGE);
    }

    // ---- 主队列（绑定死信交换机，消息被 reject 后自动转入 DLQ）----
    @Bean
    public Queue smsQueue() {
        return QueueBuilder.durable(SMS_QUEUE)
                .withArgument("x-dead-letter-exchange", SMS_DLX_EXCHANGE)
                .withArgument("x-dead-letter-routing-key", SMS_DLQ_ROUTING_KEY)
                .build();
    }

    // ---- 绑定主队列到主交换机 ----
    @Bean
    public Binding smsQueueBinding() {
        return BindingBuilder.bind(smsQueue()).to(smsExchange()).with(SMS_ROUTING_KEY);
    }

    // ---- JSON 消息转换器 ----
    @Bean
    public Jackson2JsonMessageConverter messageConverter() {
        return new Jackson2JsonMessageConverter();
    }

    @Bean
    public RabbitTemplate rabbitTemplate(ConnectionFactory connectionFactory,
                                          Jackson2JsonMessageConverter converter) {
        RabbitTemplate template = new RabbitTemplate(connectionFactory);
        template.setMessageConverter(converter);

        // 发布确认回调：消息是否到达交换机
        template.setConfirmCallback((correlationData, ack, cause) -> {
            if (ack) {
                // 消息成功到达交换机
            } else {
                // 消息未到达交换机 — 生产环境应记录日志并告警
                String id = correlationData != null ? correlationData.getId() : "unknown";
                System.err.println("[CONFIRM FAIL] message " + id + " not reached exchange: " + cause);
            }
        });

        // 退回回调：消息到达交换机但未路由到队列
        template.setReturnsCallback(returned -> {
            System.err.println("[RETURN] message routed back: " + returned.getMessage()
                    + ", reply: " + returned.getReplyText());
        });

        return template;
    }
}
