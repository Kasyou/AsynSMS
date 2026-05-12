package com.asynsms.repository;

import com.asynsms.entity.VirtualUser;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.List;

public interface VirtualUserRepository extends JpaRepository<VirtualUser, Long> {

    List<VirtualUser> findByPhoneIn(List<String> phones);
}
