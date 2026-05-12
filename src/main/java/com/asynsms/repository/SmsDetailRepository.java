package com.asynsms.repository;

import com.asynsms.entity.SmsDetail;
import com.asynsms.entity.DetailStatus;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import java.util.List;

public interface SmsDetailRepository extends JpaRepository<SmsDetail, Long> {

    List<SmsDetail> findByTaskId(Long taskId);

    long countByTaskId(Long taskId);

    long countByTaskIdAndStatus(Long taskId, DetailStatus status);

    List<SmsDetail> findByTaskIdAndStatus(Long taskId, DetailStatus status);

    boolean existsByPhoneAndStatus(String phone, DetailStatus status);

    @Modifying
    @Query("UPDATE SmsDetail d SET d.status = :status WHERE d.taskId = :taskId AND d.status = 'PENDING'")
    int cancelPendingByTaskId(Long taskId, DetailStatus status);
}
