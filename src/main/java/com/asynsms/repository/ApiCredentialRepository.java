package com.asynsms.repository;

import com.asynsms.entity.ApiCredential;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.Optional;

public interface ApiCredentialRepository extends JpaRepository<ApiCredential, Long> {

    Optional<ApiCredential> findByProviderNameAndIsActiveTrue(String providerName);
}
