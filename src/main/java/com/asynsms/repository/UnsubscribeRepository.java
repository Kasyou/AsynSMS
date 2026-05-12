package com.asynsms.repository;

import com.asynsms.entity.Unsubscribe;
import org.springframework.data.jpa.repository.JpaRepository;

public interface UnsubscribeRepository extends JpaRepository<Unsubscribe, Long> {

    boolean existsByPhone(String phone);
}
