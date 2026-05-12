package com.asynsms.repository;

import com.asynsms.entity.SmsTask;
import com.asynsms.entity.TaskStatus;
import org.springframework.data.jpa.repository.JpaRepository;
import java.time.LocalDateTime;
import java.util.List;

public interface SmsTaskRepository extends JpaRepository<SmsTask, Long> {

    List<SmsTask> findAllByOrderByCreatedAtDesc();

    List<SmsTask> findByStatusAndScheduledAtBefore(TaskStatus status, LocalDateTime time);

    List<SmsTask> findByStatus(TaskStatus status);
}
