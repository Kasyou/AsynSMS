package com.asynsms.sms;

/**
 * 短信发送抽象接口 —— 方便未来对接真实短信网关（阿里云/腾讯云/Twilio）。
 */
public interface SmsSender {

    SmsResult send(String phone, String content);
}
